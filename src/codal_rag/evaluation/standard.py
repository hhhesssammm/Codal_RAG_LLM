"""Supplementary bilingual answer metrics. No gold-dependent generation or network calls."""

from collections import Counter
from decimal import localcontext
from functools import lru_cache
from importlib.metadata import version
from importlib.resources import files
import re
import unicodedata

import yaml

from codal_rag.financial.calculation import CURRENCIES, SCALES, UNIT_SCALE, number
from codal_rag.normalization.persian import ARABIC_TO_PERSIAN, PERSIAN_TO_ASCII_DIGITS


def policy():
    cfg = yaml.safe_load(
        files("codal_rag.evaluation")
        .joinpath("metrics.yaml")
        .read_text(encoding="utf-8")
    )
    ks = cfg["cutoffs"]
    if (
        not ks
        or any(type(k) is not int or k <= 0 for k in ks)
        or sorted(set(ks)) != ks
        or cfg["finlfqa"]["generated_code_metrics"] is not False
        or cfg["semantic"]["enabled"] is not False
    ):
        raise ValueError("Invalid metric policy or unauthorized execution mode")
    return cfg


def normalize(text):
    """NFKC and script normalization. Keep punctuation, article words, signs and units."""
    if type(text) is not str:
        raise ValueError("An answer must be a string")
    t = (
        unicodedata.normalize("NFKC", text)
        .translate(ARABIC_TO_PERSIAN)
        .translate(PERSIAN_TO_ASCII_DIGITS)
        .casefold()
    )
    t = t.translate(
        str.maketrans(
            {
                "٪": "%",
                "٫": ".",
                "٬": ",",
                "−": "-",
                "\u200c": " ",
                "\u200f": "",
                "\u200e": "",
                "ـ": "",
            }
        )
    )
    t = re.sub(r"[\u064b-\u0652\u0670]", "", t)
    t = re.sub(
        r"(?<![\d,])\d{1,3}(?:,\d{3})+(?![\d,])", lambda m: m[0].replace(",", ""), t
    )
    return " ".join(t.split())


class Tokenizer:
    def tokenize(self, text):
        return re.findall(
            r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)|[^\W\d_]+|[%$€£()]", normalize(text)
        )


def prf(common, predicted, reference):
    p = common / predicted if predicted else 0.0
    r = common / reference if reference else 0.0
    return p, r, 2 * p * r / (p + r) if p + r else 0.0


def _lcs(a, b, *, alignment=False):
    """Rolling prefix lengths. Store directions only for the per-sentence union."""
    previous = [0] * (len(b) + 1)
    directions = [] if alignment else None
    for x in a:
        current = [0]
        if alignment:
            path = bytearray(len(b))
        for j, y in enumerate(b):
            if x == y:
                current.append(previous[j] + 1)
                if alignment:
                    path[j] = 1
            elif current[-1] > previous[j + 1]:
                current.append(current[-1])
                if alignment:
                    path[j] = 2
            else:
                current.append(previous[j + 1])
        previous = current
        if alignment:
            directions.append(path)
    if not alignment:
        return previous[-1]
    i, j = len(a), len(b)
    indices = set()
    while i and j:
        step = directions[i - 1][j - 1]
        if step == 1:
            i -= 1
            j -= 1
            indices.add(i)
        elif step == 2:
            j -= 1
        else:
            i -= 1
    return indices


def _summary_lcs(reference, predicted, tokenize):
    gold = [tokenize(line) for line in reference.splitlines()]
    output = [tokenize(line) for line in predicted.splitlines()]
    available = Counter(t for part in output for t in part)
    count = sum(available.values())
    common = 0
    for sentence in gold:
        indices = set()
        for candidate in output:
            indices.update(_lcs(sentence, candidate, alignment=True))
        for i in indices:
            word = sentence[i]
            if available[word]:
                available[word] -= 1
                common += 1
    return prf(common, count, sum(map(len, gold)))[2]


def answer_metrics(reference, predicted, *, long_form=False):
    """One canonical reference per question. Blank predictions count as zero overlap."""
    if not normalize(reference):
        raise ValueError("Missing answer reference")
    normalized = normalize(predicted)
    tokenize = Tokenizer().tokenize
    a, b = tokenize(reference), tokenize(predicted)
    p, r, f = prf(sum((Counter(a) & Counter(b)).values()), len(b), len(a))
    bigrams = Counter(zip(a, a[1:])) & Counter(zip(b, b[1:]))
    scores = dict(
        exact_match=float(reference == predicted),
        normalized_exact_match=float(normalize(reference) == normalized),
        token_precision=p,
        token_recall=r,
        token_f1=f,
        rouge1=f,
        rouge2=prf(sum(bigrams.values()), max(0, len(b) - 1), max(0, len(a) - 1))[2],
        rougeL=prf(_lcs(a, b), len(b), len(a))[2],
    )
    if long_form and len([s for s in reference.splitlines() if s.strip()]) > 1:
        scores["rougeLsum"] = _summary_lcs(reference, predicted, tokenize)
    return scores


@lru_cache(maxsize=1)
def _porter():
    import snowballstemmer

    if version("snowballstemmer") != policy()["snowballstemmer"]:
        raise ValueError("Use the locked Porter stemmer")
    return snowballstemmer


def numbered_rouge(reference, prediction):
    """Released English surface rules with an explicit Porter implementation adaptation."""
    stemmer = _porter().stemmer("porter")

    def words(text):
        return [
            stemmer.stemWord(t) if len(t) > 3 else t
            for t in re.findall("[a-z0-9]+", text.lower())
        ]

    a, b = words(reference), words(prediction)
    return prf(_lcs(a, b), len(b), len(a))[2]


_CURRENCY = r"us\$|usd|eur|gbp|[$€£]|ریال|تومان|دلار|یورو|پوند|rial|irr"
_SCALE = r"thousand|million|billion|هزار|میلیون|میلیارد"
_AMOUNT = re.compile(
    rf"(?P<sign>[+-]?)\s*(?:(?P<prefix>{_CURRENCY})\s*)?"
    r"(?P<value>\(\s*\d+(?:\.\d+)?\s*\)|[+-]?(?:\d+(?:\.\d+)?|\.\d+))"
    rf"\s*(?P<scale>{_SCALE})?\s*(?P<unit>{_CURRENCY}|%|درصد|percent)?"
)
_SCALE_FACTORS = {**SCALES, "هزار": 1000, "میلیون": 10**6, "میلیارد": 10**9}


def amount(text):
    """Return a single explicit quantity and its family. Never guess a unit from prose."""
    s = normalize(text)
    negative = s.startswith("(") and s.endswith(")")
    if negative:
        s = s[1:-1].strip()
    match = _AMOUNT.fullmatch(s)
    if not match:
        return None
    sign, prefix, raw, scale, suffix = match.groups()
    if (
        (prefix and suffix)
        or ((negative or sign) and raw.startswith(("(", "+", "-")))
        or (negative and sign)
    ):
        return None
    raw = re.sub(r"^([+-]?)\.", r"\g<1>0.", raw)
    raw = raw.replace(" ", "")
    unit = prefix or suffix
    if unit in {"%", "درصد", "percent"}:
        if scale:
            return None
        family = "percent"
    elif unit in {"ریال", "تومان", "rial", "irr"}:
        family = "rial"
    else:
        family = {**CURRENCIES, "دلار": "dollar", "یورو": "eur", "پوند": "gbp"}.get(
            unit, "scalar"
        )
    with localcontext() as ctx:
        ctx.prec = max(36, len(raw) + 16)
        value = number(raw) * _SCALE_FACTORS[scale or ""]
        if unit == "تومان":
            value *= UNIT_SCALE["تومان"]
        if negative or sign == "-":
            value = -value
        return value, family


def catalog(cfg):
    """Metric names include the relevance unit and the actual cutoff."""
    from codal_rag.evaluation.official import FL_FIELDS, FL_DISABLED, LABELS

    result = {}

    def add(key, group, definition):
        result[key] = dict(family=group, definition=definition)

    for k, definition in {
        "exact_match": "Literal full-string equality",
        "normalized_exact_match": "Full-string equality after script and whitespace normalization",
        "token_precision": "Multiset overlap divided by predicted tokens",
        "token_recall": "Multiset overlap divided by reference tokens",
        "token_f1": "Harmonic mean of token precision and recall",
        "rouge1": "Unigram overlap F1",
        "rouge2": "Bigram overlap F1",
        "rougeL": "Longest common subsequence F1",
        "rougeLsum": "Union LCS F1 for newline-segmented long answers",
        "sentence_cosine": "Pinned multilingual sentence similarity, no truncation",
    }.items():
        add(k, "standard_nlp", definition)
    add(
        "amount_match",
        "custom",
        "Exact value and currency or unit after explicit scaling",
    )
    for level in ("document", "passage", "span"):
        add(
            level + ".mrr",
            "custom_retrieval",
            "Reciprocal rank of the first verified hit",
        )
        for k in cfg["cutoffs"]:
            for name, definition in {
                "precision": "Relevant ranked units / K",
                "recall": "Fraction of distinct verified targets found",
                "hit_rate": "At least one verified hit",
                "ndcg": "Binary discounted gain / ideal gain",
            }.items():
                add(f"{level}.{name}@{k}", "custom_retrieval", definition)
    for k in LABELS:
        add(
            "fb." + k,
            "official_definition",
            "FinanceBench human label share among reviewed answers",
        )
    for k in FL_DISABLED:
        add(
            "fl." + k,
            "official_definition",
            "Published FinLFQA measure, disabled in this phase",
        )
    for k in FL_FIELDS:
        add(
            "fl." + k,
            "adapted_benchmark",
            {
                "rougeL_stemmed": "English stemmed ROUGE-L on numbered clauses",
                "knowledge_recall": "Recall of resolved knowledge strings",
                "numerical": "Distinct value matching with published scales and tolerance",
                "evidence": "Mean per-ticker score on valid local paragraph IDs",
            }[k if k.startswith(("rouge", "knowledge")) else k.split("_")[0]],
        )
    return result
