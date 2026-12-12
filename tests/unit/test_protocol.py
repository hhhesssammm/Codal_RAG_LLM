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


def test_v3_alternatives_and_wrong_financial_period():
    from codal_rag.evaluation.unified import retrieval
    from tests.unit.test_studio import sample
    from codal_rag.documents.canonical import span
    from codal_rag.extraction.atomic import parse
    from tests.integration.test_adaptive_v3 import atom
    import pytest

    doc, q = sample()
    alt = span(doc, doc["blocks"][3], row_id="r2", column_id="c1")
    q["gold_claims"][0]["evidence_sets"].append([alt])
    hit = dict(
        chunk=dict(
            document_id="d",
            document_version="1",
            chunk_id="real",
            source_spans=[alt],
            financial_period="other",
        )
    )
    result = retrieval(q, dict(ranking=[hit], context=[]), {"d": doc})
    assert (
        result["recall@5"] == 1
        and result["incorrect_period_rate"] == 1
        and result["final_context_coverage"] == 0
    )
    with pytest.raises(ValueError, match="citation"):
        parse(dict(answer="x", status="answerable", claims=[atom("fake")]), [hit])


def test_actual_chat_template_accounting():
    from codal_rag.extraction.tokens import ModelCounter

    class Tokenizer:
        def encode(self, text, add_special_tokens):
            return text.split()

        def apply_chat_template(self, items, **kwargs):
            return [1] * 10

    row = measure(
        ModelCounter(Tokenizer()),
        "system",
        "q",
        "a b",
        "context",
        "rendered",
        {"prompt_tokens": 12, "completion_tokens": 3},
    )
    assert (
        row["rendered_input_tokens"] == 10
        and row["total_input_tokens"] == 12
        and row["evidence_tokens"] == 2
    )
