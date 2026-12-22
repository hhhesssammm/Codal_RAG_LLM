"""Private, offline adapters for paper labels and FinLFQA's released structured outputs."""

from dataclasses import dataclass
from decimal import Decimal
from math import isfinite

from codal_rag.benchmark.external.alignment import Prediction, align
from codal_rag.benchmark.external.registry import FB, FL, Identity, MappingStatus
from codal_rag.evaluation.standard import numbered_rouge, policy, prf
from codal_rag.evaluation.unified import mean
from codal_rag.storage.json_io import digest

CORRECTION = "finlfqa-id-aligned/1"
LABELS = ("correct", "incorrect", "failure_to_answer")
JUDGE = ("accuracy", "numerical_correctness", "supporting_evidence", "overall")
FL_DISABLED = (
    "bertscore",
    "code_execution_success",
    "code_recall",
    *("judge_" + k for k in JUDGE),
)
FL_FIELDS = (
    "rougeL_stemmed",
    "numerical_precision",
    "numerical_recall",
    "numerical_f1",
    "evidence_precision",
    "evidence_recall",
    "evidence_f1",
    "knowledge_recall",
)


@dataclass(frozen=True)
class ExtractedPrediction(Prediction):
    """No executable fields. None denotes absent extraction, [] denotes an explicit empty set."""

    numbers: list | None = None
    evidence: dict | None = None
    knowledge: list | None = None


def _numbers(values):
    return isinstance(values, list) and all(
        type(x) is int or (type(x) is float and isfinite(x)) for x in values
    )


def numerical(reference, predicted, settings):
    """Adapted maximum one-to-one matching of distinct numeric values, with published scales."""
    if not _numbers(reference) or not reference or not _numbers(predicted):
        return None
    gold = sorted({Decimal(str(x)) for x in reference})
    supplied = sorted({Decimal(str(x)) for x in predicted})
    scales = [Decimal(x) for x in settings["scales"]]
    rel, absolute = Decimal(settings["relative"]), Decimal(settings["absolute"])

    def matches(x, y):
        return any(
            abs(v - y) <= max(absolute, rel * max(abs(v), abs(y)))
            for v in (x * s for s in scales)
        )

    edges = [[j for j, y in enumerate(gold) if matches(x, y)] for x in supplied]
    paired = {}

    def augment(i, seen):
        for j in edges[i]:
            if j in seen:
                continue
            seen.add(j)
            if j not in paired or augment(paired[j], seen):
                paired[j] = i
                return True
        return False

    for i in range(len(supplied)):
        augment(i, set())
    return prf(len(paired), len(supplied), len(gold))


def _attribution(ref, extraction):
    """Macro P/R/F1 across the two tickers, never join an invalid slot or discard one."""
    ctx = dict(ref.context)
    if (
        ref.integrity.mapping != MappingStatus.PARAGRAPH
        or len(ctx) != 2
        or not isinstance(extraction, dict)
        or set(extraction) - set(ctx)
    ):
        return None
    gold = {ticker: set() for ticker in ctx}

    def addressable(ticker, values):
        return isinstance(values, list) and all(
            type(i) is int and 0 <= i < len(ctx[ticker]) and ctx[ticker][i].strip()
            for i in values
        )

    for c in ref.clauses:
        annotation = c.get("evidence")
        if not isinstance(annotation, dict) or set(annotation) != set(ctx):
            return None
        for ticker, values in annotation.items():
            if not addressable(ticker, values):
                return None
            gold[ticker].update(values)
    if not any(gold.values()):
        return None
    rows = []
    for ticker, expected in gold.items():
        values = extraction.get(ticker, [])
        if not addressable(ticker, values):
            return None
        actual = set(values)
        rows.append(prf(len(actual & expected), len(actual), len(expected)))
    return tuple(mean(values) for values in zip(*rows))


def finlfqa(references, predictions, *, split, subset=None):
    """Bind all source fields to one reference object. Return no text or attribution labels."""
    settings = policy()["finlfqa"]
    if settings["correction"] != CORRECTION:
        raise ValueError("Unknown ID alignment revision")
    rows = {}
    for pair in align(references, predictions, split=split, subset=subset):
        ref, pred = pair.reference, pair.prediction
        rid = ref.key.original_id
        if type(ref.raw.get("id")) is not int or ref.raw["id"] != rid:
            raise ValueError("Raw ID differs from reference key")
        metrics = dict.fromkeys(FL_FIELDS)
        reasons = dict.fromkeys(FL_FIELDS, "unavailable_reference_or_extraction")
        rows[rid] = dict(
            id=rid,
            version=CORRECTION,
            missing=pred is None,
            metrics=metrics,
            reasons=reasons,
        )
        if pred is None:
            continue
        if not isinstance(pred, ExtractedPrediction) or type(pred.text) is not str:
            raise ValueError("Invalid prediction format")
        clauses = [c.get("clause") for c in ref.clauses]
        if clauses and all(type(c) is str and c.strip() for c in clauses):
            numbered = "\n".join(f"{i}. {c}" for i, c in enumerate(clauses, 1))
            metrics["rougeL_stemmed"] = numbered_rouge(numbered, pred.text)
        for group, values in (
            (
                "numerical",
                numerical(
                    ref.raw.get("numerical_values"), pred.numbers, settings["numerical"]
                ),
            ),
            ("evidence", _attribution(ref, pred.evidence)),
        ):
            if values is not None:
                for key, x in zip(("precision", "recall", "f1"), values):
                    metrics[group + "_" + key] = x
        if (
            ref.integrity.mapping != MappingStatus.PARAGRAPH
            or pred.evidence is not None
        ):
            for k in ("evidence_precision", "evidence_recall", "evidence_f1"):
                reasons[k] = (
                    "unresolved_reference"
                    if ref.integrity.mapping != MappingStatus.PARAGRAPH
                    else "invalid_prediction_reference"
                )
        knowledge = [c.get("professional knowledge") for c in ref.clauses]
        if (
            "knowledge_recall" in ref.integrity.eligible_metrics
            and all(type(x) is str for x in knowledge)
            and isinstance(pred.knowledge, list)
            and all(type(x) is str for x in pred.knowledge)
        ):
            targets = {x for x in knowledge if len(x) > 10}
            if targets:
                metrics["knowledge_recall"] = len(
                    targets.intersection(pred.knowledge)
                ) / len(targets)
        rows[rid]["reasons"] = {k: v for k, v in reasons.items() if metrics[k] is None}
    return rows


def financebench_label(record, decision):
    """Only an independent label bound to the exact saved answer can supply correctness."""
    if decision is None:
        return dict.fromkeys(LABELS)
    if (
        decision.get("basis") != "human"
        or type(decision.get("reviewer_id")) is not str
        or not decision["reviewer_id"].strip()
        or decision.get("artifact_hash") != digest(record)
        or decision.get("label") not in LABELS
    ):
        raise ValueError("Invalid or unbound FinanceBench decision")
    return {k: float(k == decision["label"]) for k in LABELS}


def audit_financebench(references, mappings):
    """Private inventory only. Join every question and ordinal, including incomplete rows."""
    if digest(mappings) != policy()["financebench"]["crosswalk_hash"]:
        raise ValueError("Unreviewed FinanceBench mapping revision")
    by_id = {}
    for ref in references:
        key = Identity(**ref["key"])
        if (key.benchmark, key.revision, key.split) != (
            FB.name,
            FB.revision,
            "OPEN_SOURCE",
        ) or (
            type(key.original_id) is not str
            or not key.original_id
            or key.original_id in by_id
        ):
            raise ValueError("Duplicate or incompatible FinanceBench identity")
        by_id[key.original_id] = ref["raw"]["evidence"]
    status = {}
    for row in mappings:
        key = row["key"]
        rid = key["original_id"]
        i = row["evidence_index"]
        if (
            (key["benchmark"], key["revision"], key["split"])
            != (FB.name, FB.revision, "OPEN_SOURCE")
            or rid not in by_id
            or type(i) is not int
            or not 0 <= i < len(by_id[rid])
            or (rid, i) in status
        ):
            raise ValueError("Invalid evidence join")
        original = by_id[rid][i]
        if (
            row["quote_hash"] != digest(original["evidence_text"])
            or row["document_id"] != original["doc_name"]
            or row["original_index"] != original["evidence_page_num"]
        ):
            raise ValueError("Evidence mapping drift")
        status[rid, i] = (
            row["native_status"] in {"exact", "verified_structural"}
            and row["status"] == "complete_position"
            and bool(row["links"])
        )
    flags = {
        rid: bool(items) and all(status.get((rid, i), False) for i in range(len(items)))
        for rid, items in by_id.items()
    }
    inventory = dict(
        questions=len(by_id),
        references=sum(map(len, by_id.values())),
        complete_questions=sum(flags.values()),
        complete_references=sum(status.values()),
    )
    if (
        inventory != policy()["financebench"]["inventory"]
        or len(status) != inventory["references"]
    ):
        raise ValueError("FinanceBench coverage requires a reviewed revision")
    return flags


def provenance():
    return dict(
        financebench=FB.git_revision, finlfqa=FL.git_revision, correction=CORRECTION
    )
