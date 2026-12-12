from copy import deepcopy
import pytest
from codal_rag.benchmark.schema import snapshot, template, validate, STATES, public
from codal_rag.benchmark.store import Studio
from codal_rag.documents.canonical import build, span
from tests.unit.test_documents import META, TEXT


def sample():
    doc = build(META, [(1, TEXT)])
    s = span(doc, doc["blocks"][2])
    c = dict(
        claim_id="c",
        claim_text="متن نمونه",
        inference_level="explicit",
        conceptual_labels=[],
        evidence_sets=[[s]],
    )
    q = dict(
        template(),
        question_id="q",
        question_text="نمونه",
        question_type="fixture",
        company_id="co",
        industry="synthetic",
        synthetic=True,
        reference_answer=c["claim_text"],
        gold_claims=[c],
        annotator_id="writer",
    )
    return doc, q


def test_workflow(tmp_path):
    doc, q = sample()
    db = Studio(tmp_path / "db")
    current = db.save(dict(q, annotation_status="human_validated"), "writer")
    assert current["annotation_status"] == "draft"
    with pytest.raises(ValueError):
        db.save(q, "other")
    with pytest.raises(ValueError):
        db.save(current, "model", action="reviewed")
    for stage in STATES[1:]:
        current = db.save(current, "reader", action=stage, docs={"d": doc}, human=True)
    assert len(db.history("q")) == 5
    with pytest.raises(ValueError):
        db.save(current, "writer")
    data = db.freeze([doc], "v1", "v1")
    assert validate(data)
    with pytest.raises(ValueError):
        db.freeze([doc], "v1", "v1")
    assert set(public(q)) == {"question_text", "question_id"}
    data["questions"][0]["reference_answer"] = "changed"
    with pytest.raises(ValueError, match="hash"):
        validate(data)


def test_schema_checks():
    doc, q = sample()
    with pytest.raises(ValueError, match="leakage"):
        snapshot(
            [doc, build(dict(META, document_id="other", split="test"), [(2, TEXT)])],
            [q],
            "1",
            "1",
        )
    with pytest.raises(ValueError):
        snapshot([doc], [q], "1", "1", "proposal")
    control = dict(q, answerability=False, reference_answer="", gold_claims=[])
    assert snapshot([doc], [control], "1", "1")
    invalid = deepcopy(q)
    invalid["gold_claims"][0]["inference_level"] = "latent"
    with pytest.raises(ValueError, match="complementary"):
        snapshot([doc], [invalid], "1", "1")
    with pytest.raises(ValueError):
        snapshot([doc], [dict(q, company_id="bad")], "1", "1")


def test_suggested_gold_always_unreviewed():
    from codal_rag.benchmark.store import draft

    doc, q = sample()

    class UnsafeReview:
        model = "fixture"

        def generate_json(self, *args):
            return dict(q, annotation_status="human_validated", human_review=True)

    row = draft(UnsafeReview(), doc)
    assert (
        row["question_origin"] == "llm_draft"
        and row["annotation_status"] == "draft"
        and not row.get("human_review")
    )
    q["gold_claims"][0]["evidence_sets"][0][0]["text"] = "wrong"
    with pytest.raises(ValueError, match="Unanchored"):
        draft(UnsafeReview(), doc)
