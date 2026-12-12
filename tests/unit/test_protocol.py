from codal_rag.evaluation.benchmark import allowed_scope, public_question
from codal_rag.evaluation.research_metrics import evidence_metrics, score_question
from codal_rag.extraction.tokens import Estimate, measure
from tests.unit.test_research import benchmark
from tests.unit.test_egar import extraction, claim


def test_decoy_and_split():
    b = benchmark()
    q = b["questions"][0]
    docs = b["documents"] + [
        dict(document_id="distractor", split="development"),
        dict(document_id="secret", split="test"),
    ]
    assert not public_question(q)["scope"]["document_ids"]
    assert allowed_scope(docs, q["split"]).document_ids == ("distractor", "report")


def test_position_union_and_document_version():
    g = dict(document_id="d", document_version="v", block_id="b", start=1, end=8)

    def hit(**kw):
        return {"chunk": {"document_id": "d", "source_spans": [{**g, **kw}]}}

    assert evidence_metrics([hit(end=4), hit(start=4)], [[g]])["recall@5"] == 1
    for bad in [hit(start=5), hit(block_id="other"), hit(document_version="2")]:
        assert evidence_metrics([hit(end=4), bad], [[g]])["recall@5"] == 0


def test_unsupported_claim_and_wrong_level():
    b = benchmark()
    output = {
        "extraction": extraction("explicit", [claim("test")]),
        "evidence": [dict(evidence_id="E1")],
    }
    row = dict(
        prediction_id="explicit:0",
        gold_claim_id="G1",
        correct=True,
        semantic_support=False,
    )

    def score():
        return score_question(
            b["questions"][0],
            b["annotations"]["Q1"],
            output,
            dict(assessment_method="llm_judged", claims=[row]),
        )

    assert score()["claim_f1"] == 0 and score()["semantic_claim_f1"] == 1
    row["semantic_support"] = True
    assert score()["claim_f1"] == 1 and score()["inference_level_accuracy"] == 0
    output["evidence"] = []
    assert score()["claim_f1"] == 0
    assert measure(Estimate(), "الف", "ب", "پ", "ت", "ث")["input_basis"].startswith(
        "estimated"
    )
