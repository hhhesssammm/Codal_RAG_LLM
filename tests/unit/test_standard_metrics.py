from dataclasses import replace
from math import log2
import json

import pytest

from codal_rag.benchmark.external.adapters import finlfqa as adapt
from codal_rag.benchmark.external.registry import FL, Identity
from codal_rag.benchmark.integration import Selection, SHARED, SUPPLIED
from codal_rag.evaluation.official import (
    ExtractedPrediction,
    finlfqa,
    financebench_label,
    numerical,
    audit_financebench,
)
from codal_rag.evaluation.retrieval import verified_ranking
from codal_rag.evaluation.semantic import SemanticEvaluator
from codal_rag.evaluation.spans import evidence_id
from codal_rag.evaluation.standard import (
    amount,
    answer_metrics,
    policy,
    catalog,
    numbered_rouge,
)
from codal_rag.evaluation.unified import standard_scores
from codal_rag.storage.json_io import digest

FB = Selection("financebench", SHARED, "OPEN_SOURCE", "notebook84")
CTX = Selection("finlfqa", SUPPLIED, "validation")


def test_exact_token_and_rouge_hand_calculations():
    values = answer_metrics("A B B C", "a b d")
    assert values["exact_match"] == values["normalized_exact_match"] == 0
    assert values["token_precision"] == pytest.approx(2 / 3)
    assert values["token_recall"] == 0.5
    for name in ("token_f1", "rouge1", "rougeL"):
        assert values[name] == pytest.approx(4 / 7)
    assert values["rouge2"] == pytest.approx(2 / 5)
    assert "rougeLsum" not in values
    v = answer_metrics("درآمد ۲۰\nهزینه ۱۰", "هزینه 10\nدرآمد 20", long_form=True)
    assert v["rougeL"] == 0.5 and v["rougeLsum"] == 1
    assert answer_metrics("درآمد ۲۰", "درآمد ۲۰")["exact_match"] == 1
    assert answer_metrics("profits", "profit")["rougeL"] == 0
    assert numbered_rouge("1. profits", "1. profit") == 1
    with pytest.raises(ValueError):
        answer_metrics(" ", "")


def test_unicode_signs_and_zero():
    v = answer_metrics("  كالا\u200cي ۱٬۰۰۰٫۵٪ ", "کالا ی 1000.5%")
    assert v["exact_match"] == 0 and v["normalized_exact_match"] == v["token_f1"] == 1
    assert answer_metrics("12", "−۱۲")["token_f1"] == 0
    assert answer_metrics("0", "")["token_f1"] == 0
    assert answer_metrics("5%", "5")["normalized_exact_match"] == 0


@pytest.mark.parametrize(
    "a,b",
    [
        ("(1,250.50)", "−۱۲۵۰٫۵"),
        ("٠٫٥٪", "0.5 percent"),
        ("USD (1,200) thousand", "-1200000 USD"),
        ("($1.2 million)", "-۱۲۰۰۰۰۰ دلار"),
        ("۱۲ میلیون تومان", "120,000,000 ریال"),
        ("۲٫۵ میلیارد ریال", "2500000000 IRR"),
        ("(۳٫۵٪)", "-3.5%"),
        ("€1.02 billion", "1020 million EUR"),
        ("1.2 million", "1200 thousand"),
    ],
)
def test_explicit_scalar_equivalence(a, b):
    assert amount(a) is not None and amount(a) == amount(b)


def test_no_guessed_scale_or_currency():
    for text in (
        "12,34",
        "USD 10 EUR",
        "Revenue 50 million",
        "-(-1)",
        "10% million",
        "1.2.3",
        "1,00,000",
        "(12)% million",
    ):
        assert amount(text) is None
    assert amount("1%") != amount("0.01") != amount("1")
    assert amount("USD 5") != amount("$5") != amount("EUR 5")
    assert amount("5") != amount("5 million")
    assert amount("900000000000000000000000000000000001") != amount(
        "900000000000000000000000000000000002"
    )


def test_local_semantic_contract_no_fallback_or_truncation():
    class Fake:
        max_seq_length = 3

        class tokenizer:
            @staticmethod
            def encode(x, **kw):
                assert kw["truncation"] is False
                return x.split()

        def encode(self, texts, normalize_embeddings):
            assert normalize_embeddings
            return [[1, 0], [0.6, 0.8]]

    mock = SemanticEvaluator(model=Fake())
    with pytest.raises(ValueError, match="revision"):
        mock.untruncated_similarity("text", "tokens")
    mock.revision = policy()["semantic"]["revision"]
    assert mock.untruncated_similarity("text", "tokens") == pytest.approx(0.6)
    assert mock.untruncated_similarity("a b c d", "tokens") is None
    assert SemanticEvaluator().untruncated_similarity("a", "b") is None


def source(doc, block="p", lo=0, hi=9, version="1"):
    s = dict(
        document_id=doc, document_version=version, block_id=block, start=lo, end=hi
    )
    return dict(s, evidence_id=evidence_id(s))


def hit(s):
    return dict(
        chunk=dict(
            document_id=s["document_id"],
            document_version=s["document_version"],
            source_spans=[s],
        )
    )


@pytest.mark.parametrize("level", ["document", "passage", "span"])
def test_rankings_ignore_duplicate_units_and_keep_fixed_k(level):
    a = source("a")
    b = source("b")
    missing = source("a", version="2")
    ranking = list(map(hit, [missing, a, a, b]))
    qrels = dict(complete=True, verified=True, level=level, items=[a, b])
    s = verified_ranking(ranking, qrels, level, [1, 2, 3, 5])
    assert s["mrr"] == 0.5 and s["hit_rate@1"] == 0 and s["hit_rate@2"] == 1
    assert s["precision@5"] == 0.4 and s["recall@2"] == 0.5
    assert s["ndcg@3"] == pytest.approx((1 / log2(3) + 0.5) / (1 + 1 / log2(3)))
    assert verified_ranking([], qrels, level, [5])["mrr"] == 0
    assert verified_ranking(None, qrels, level, [5]) is None
    for field in ("complete", "verified"):
        assert (
            verified_ranking(ranking, dict(qrels, **{field: False}), level, [1]) is None
        )
    with pytest.raises(ValueError):
        verified_ranking(ranking, dict(qrels, level="other"), level, [1])


def test_relevance_is_level_and_coordinate_specific():
    target = source("d", "p")
    hits = list(map(hit, [source("d", "other"), source("d", "p", hi=7), target]))
    for level, expected in [("document", 1), ("passage", 0.5), ("span", 1 / 3)]:
        rel = dict(level=level, verified=True, complete=True, items=[target])
        assert verified_ranking(hits, rel, level, [1])["mrr"] == expected
    with pytest.raises(ValueError, match="identity"):
        verified_ranking(hits, dict(rel, items=[dict(target, end=7)]), "span", [2])
    with pytest.raises(ValueError):
        verified_ranking(hits, rel, "span", [0])


def reference(i, idx=2):
    clause = dict(
        cid=0,
        clause=f"Value {i}",
        evidence={"AAA": [idx], "BBB": [0]},
        inference=[],
        code="",
        code_execution_result="",
        **{"professional knowledge": "Interest expense"},
    )
    return dict(
        id=i,
        question=f"Query {i}",
        answer=f"Value {i}",
        clauses=json.dumps([clause]),
        numerical_values=[i + 7],
        context=json.dumps({"AAA": ["x", "", "correct"], "BBB": ["second"]}),
        **{"professional knowledge list": ["Interest expense"]},
    )


def pred(i):
    key = Identity("finlfqa", FL.revision, "validation" if i < 302 else "test", i)
    return ExtractedPrediction(
        key, f"1. Value {i}", [i + 7], {"AAA": [2], "BBB": [0]}, ["Interest expense"]
    )


def test_reproduce_positional_defect_and_verify_all_id_joins():
    # Minimal positional operation only. No imports from the released evaluator.
    positions = list(range(302, 1008))
    assert positions[302] == 604
    assert sum(i < len(positions) and positions[i] != i for i in positions) == 404
    assert sum(i >= len(positions) for i in positions) == 302
    with pytest.raises(IndexError):
        _ = positions[706]
    for split, ids in [("validation", range(302)), ("test", range(302, 1008))]:
        refs = adapt([reference(i) for i in ids], split)
        aligned = finlfqa(refs, [pred(i) for i in reversed(ids)], split=split)
        assert list(aligned) == list(ids)
        assert all(set(r["metrics"].values()) == {1.0} for r in aligned.values())
        assert all(r["version"] == "finlfqa-id-aligned/1" for r in aligned.values())


def test_subset_invalid_keys_missing_and_misaligned_numerical_references():
    refs = adapt([reference(302), reference(999), reference(1007)], "test")
    result = finlfqa(refs, [pred(1007), pred(302)], split="test")
    assert result[999]["missing"] and all(
        v is None for v in result[999]["metrics"].values()
    )
    assert (
        result[302]["metrics"]["numerical_f1"] == 1
        and result[1007]["metrics"]["numerical_f1"] == 1
    )
    assert list(finlfqa(refs, [pred(302)], split="test", subset=[1007, 302])) == [
        1007,
        302,
    ]
    for bad in (
        [pred(302), pred(302)],
        [pred(1008)],
        [pred(0)],
        [pred(900)],
        [replace(pred(302), key=replace(pred(302).key, original_id=False))],
        [replace(pred(302), key=replace(pred(302).key, original_id="302"))],
    ):
        with pytest.raises(ValueError):
            finlfqa(refs, bad, split="test")
    with pytest.raises(ValueError):
        finlfqa(refs, [pred(302)], split="test", subset=[999])
    with pytest.raises(ValueError):
        finlfqa(refs + refs, [], split="test")


@pytest.mark.parametrize("bad", [1, None, -1, 42, True])
def test_bad_slots_stay_unresolved_without_erasing_answers(bad):
    refs = adapt([reference(302, bad)], "test")
    row = finlfqa(refs, [pred(302)], split="test")[302]
    assert row["metrics"]["evidence_recall"] is None
    assert row["reasons"]["evidence_recall"] == "unresolved_reference"
    assert row["metrics"]["rougeL_stemmed"] == 1
    refs = adapt([reference(302)], "test")
    bad_pred = replace(pred(302), evidence={"AAA": [bad]})
    row = finlfqa(refs, [bad_pred], split="test")[302]
    assert row["reasons"]["evidence_precision"] == "invalid_prediction_reference"


def test_numeric_matching_and_no_generated_code():
    settings = policy()["finlfqa"]["numerical"]
    assert numerical([3.97], [3.965, 3.965], settings) == (1, 1, 1)
    assert numerical([0], [0.000009], settings) == (1, 1, 1)
    assert numerical([2, 4], [2, 2], settings) == pytest.approx((1, 0.5, 2 / 3))
    assert numerical([1000000], [1], settings) == (1, 1, 1)
    assert numerical([1], [], settings) == (0, 0, 0)
    assert numerical([], [], settings) is None
    assert numerical([1], [True], settings) is None
    assert numerical([1], [float("inf")], settings) is None
    assert numerical([1], ["__import__('sys').exit(1)"], settings) is None
    assert settings and policy()["finlfqa"]["generated_code_metrics"] is False


def test_independent_human_label_is_bound_to_artifact():
    r = dict(response=dict(status="insufficient_evidence", answer=""))
    assert financebench_label(r, None)["correct"] is None
    label = dict(
        basis="human",
        reviewer_id="fixture",
        artifact_hash=digest(r),
        label="failure_to_answer",
    )
    assert financebench_label(r, label) == dict(
        correct=0, incorrect=0, failure_to_answer=1
    )
    for bad in [
        dict(label, basis="llm"),
        dict(label, reviewer_id=""),
        dict(label, artifact_hash="stale"),
    ]:
        with pytest.raises(ValueError):
            financebench_label(r, bad)
    with pytest.raises(ValueError):
        audit_financebench([], [])
    assert policy()["financebench"]["inventory"] == dict(
        questions=150, references=189, complete_questions=51, complete_references=66
    )


def test_zero_is_distinct_from_missing_failed_unavailable_and_inapplicable():
    cfg = policy()
    scores = dict(
        reference=dict(answer="USD 1 million"), metrics=list(catalog(cfg)), config=cfg
    )
    record = dict(
        response=dict(answer="EUR 1 million", status="answerable"), ranking=[]
    )
    observed = standard_scores(FB, record=record, **scores)
    assert (
        observed["metrics"]["amount_match"] == 0
        and observed["states"]["exact_match"] == "scored"
    )
    assert (
        observed["states"]["fb.correct"] == "unavailable"
        and observed["states"]["span.mrr"] == "unavailable"
    )
    assert observed["states"]["fl.evidence_f1"] == "inapplicable"
    for r, state in [
        (None, "missing"),
        (dict(response=dict(status="system_failure")), "failed"),
    ]:
        result = standard_scores(FB, record=r, **scores)
        assert (
            result["metrics"]["exact_match"] is None
            and result["states"]["exact_match"] == state
        )
    supplied = standard_scores(CTX, record=record, **scores)
    assert supplied["states"]["document.mrr"] == "inapplicable"
    assert (
        supplied["states"]["fl.code_recall"]
        == supplied["states"]["fl.bertscore"]
        == "unavailable"
    )
