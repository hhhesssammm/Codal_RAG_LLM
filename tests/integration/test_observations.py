"""When input is answerable, an attempted failure is an observed zero in v4."""

import pytest
from codal_rag.evaluation.unified import score
from codal_rag.experiments.report import evaluate, export
from codal_rag.storage.json_io import load_json, save_json
from tests.integration.test_thesis import (
    sample,
    snapshot,
    execute,
    Settings,
    Fixture,
    Estimate,
)


@pytest.mark.parametrize(
    "status,stop",
    [
        ("system_failure", "preparation_or_diagnostic_failure"),
        ("system_failure", "service_or_validation_failure"),
        ("system_failure", "budget_or_timeout"),
        ("unverifiable", "context_budget"),
        ("insufficient_evidence", "no_hits"),
    ],
)
def test_failure_vs_control(status, stop):
    doc, q = sample()
    record = dict(
        response=dict(status=status, claims=[]), stop=stop, ranking=[], context=[]
    )
    metrics, _ = score(q, record, {"d": doc})
    assert all(
        metrics[k] == 0
        for k in (
            "claim_precision",
            "claim_recall",
            "claim_f1",
            "grounded_precision",
            "grounded_recall",
            "grounded_claim_f1",
        )
    )
    assert metrics["system_failure_rate"] == (status == "system_failure")
    if status == "system_failure":
        assert score(q, record, {"d": doc}, legacy=True)[0]["grounded_claim_f1"] is None
        record.update(
            retrieval={},
            ranking=[
                dict(
                    chunk=dict(
                        q["gold_claims"][0]["evidence_sets"][0][0],
                        source_spans=q["gold_claims"][0]["evidence_sets"][0],
                        financial_period="fixture",
                    )
                )
            ],
        )
        assert score(q, record, {"d": doc})[0]["recall@5"] == 1
    control = dict(q, answerability=False, gold_claims=[])
    m, _ = score(control, record, {"d": doc})
    assert m["grounded_claim_f1"] is None and m["correct_abstention_rate"] == (
        status == "insufficient_evidence"
    )
    assert m["false_answer_rate"] == 0


def test_unobserved_repeats_and_resume(tmp_path, smoke_config):
    doc, q = sample()
    data = snapshot([doc], [q], "1", "1")
    root = tmp_path / "run"

    def run(**kwargs):
        execute(
            data,
            smoke_config,
            Settings(smoke=True, repeats=2),
            ["B1"],
            root,
            generator=Fixture(),
            counter=Estimate(),
            **kwargs,
        )

    run(cancel=lambda: len(list(root.glob("raw/*"))) == 1)
    with pytest.raises(ValueError, match="incomplete"):
        evaluate(data, root)
    partial = evaluate(data, root, partial=True)
    assert partial["run_state"] == "cancelled" and partial["missing_observations"] == [
        "1-B1-q"
    ]
    assert partial["attempts"]["B1"]["grounded_claim_f1"] == dict(
        n=1, missing=1, zeros=0, ineligible=0, companies=1, mean=1
    )
    assert partial["rows"][1]["metrics"]["system_failure_rate"] is None
    assert (export(partial, root) / "results.csv").exists()
    run(resume=True)
    assert not evaluate(data, root)["partial"]
    path = root / "run.json"
    manifest = load_json(path)
    del manifest["tasks"]["1-B1-q"]
    save_json(manifest, path)
    assert evaluate(data, root, partial=True)["partial"]


def test_false_answer_is_separate(tmp_path, smoke_config):
    doc, q = sample()
    control = dict(
        q,
        answerability=False,
        question_id="control",
        gold_claims=[],
        reference_answer="",
    )
    data = snapshot([doc], [q, control], "1", "1")
    root = execute(
        data,
        smoke_config,
        Settings(smoke=True),
        ["P2"],
        tmp_path / "run",
        generator=Fixture(),
        counter=Estimate(),
    )
    m = evaluate(data, root)["overall"]["P2"]
    assert (
        m["false_answer_rate"]["mean"] == 1
        and m["correct_abstention_rate"]["mean"] == 0
    )
    assert m["grounded_claim_f1"] == dict(
        n=1, missing=0, zeros=0, ineligible=1, companies=1, mean=1
    )
