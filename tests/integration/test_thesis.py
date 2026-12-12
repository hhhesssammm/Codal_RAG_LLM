from copy import deepcopy
from dataclasses import replace
import json
import pytest
from codal_rag.experiments.registry import PRIMARY, Settings
from codal_rag.experiments.manager import execute, read_record
from codal_rag.experiments.report import evaluate, export
from codal_rag.extraction.tokens import Estimate
from codal_rag.benchmark.schema import snapshot
from codal_rag.evaluation.unified import score
from codal_rag.evaluation.judging import alpha
from codal_rag.storage.json_io import load_json, save_json, digest
from codal_rag.cli import main
from tests.unit.test_studio import sample
from tests.unit.test_methods import Stub
from tests.integration.test_adaptive_v3 import atom


class Fixture(Stub):
    def generate_json(self, system, user):
        if "topics" in system:
            return super().generate_json()
        assert "PRIVATE_GOLD" not in user and "secret_tag" not in user
        items = json.loads(user)["evidence"]
        keys = [i["id"] for i in items if "متن نمونه" in i["text"]]
        if not keys:
            return dict(claims=[], status="insufficient_evidence", answer="")
        c = dict(atom("a"), claim_text="متن نمونه", evidence_ids=keys[:1])
        return dict(claims=[c], status="answerable", answer=c["claim_text"])


def checkpoint_diagnostics(root, report):
    """Read each verified synthetic artifact, including attempts with no metric."""
    tasks = load_json(root / "run.json")["tasks"]
    for row in sorted(report["rows"], key=lambda r: r["task"]):
        task = tasks[row["task"]]
        record = read_record(root, task)
        metrics = row["metrics"]
        yield dict(
            method=task["method"],
            repeat=task["repeat"],
            task=row["task"],
            ranking=[
                (hit["rank"], hit["chunk"]["chunk_id"], hit["score"])
                for hit in record["ranking"]
            ],
            spans={
                hit["chunk"]["chunk_id"]: [
                    (
                        s["block_id"],
                        s["start"],
                        s["end"],
                        s.get("row_id"),
                        s.get("column_id"),
                    )
                    for s in hit["chunk"]["source_spans"]
                ]
                for hit in record["ranking"]
            },
            context=[h["chunk"]["chunk_id"] for h in record["context"]],
            claims=[
                (c["claim_text"], c["evidence_ids"])
                for c in record["response"]["claims"]
            ],
            decisions=row["claims"],
            complete=metrics.get("final_complete"),
            f1=metrics["grounded_claim_f1"],
            failure=metrics["system_failure_rate"],
            status=record["response"]["status"],
            stop=record.get("stop"),
            error=record.get("error_type"),
        )


def test_checkpoint_and_frozen_controls(tmp_path, smoke_config):
    doc, q = sample()
    q["reference_answer"] = "PRIVATE_GOLD"
    data = snapshot([doc], [q], "1", "1")
    cfg = Settings(smoke=True, repeats=2)
    root = tmp_path / "run"

    def run(dataset=data, **options):
        return execute(
            dataset,
            smoke_config,
            cfg,
            PRIMARY,
            root,
            generator=Fixture(),
            reranker=Fixture(),
            counter=Estimate(),
            **options,
        )

    with pytest.raises(ValueError):
        run(split="test")
    run(cancel=lambda: len(list(root.glob("raw/*.json"))) == 1)
    first = next(root.glob("raw/*.json"))
    original = first.read_bytes()
    with pytest.raises(ValueError, match="mismatch"):
        run(snapshot([doc], [q], "2", "1"), resume=True)
    run(resume=True)
    assert first.read_bytes() == original and len(list(root.glob("raw/*.json"))) == 18
    with pytest.raises(FileExistsError):
        run()
    report = evaluate(data, root, resamples=10)
    assert report["status"] == "synthetic"
    checks = list(checkpoint_diagnostics(root, report))
    assert len(checks) == 18
    for check in checks:
        print("checkpoint", json.dumps(check, ensure_ascii=True, separators=(",", ":")))
    failed = [check for check in checks if check["f1"] != 1 or check["failure"]]
    means = {
        k: v["grounded_claim_f1"]
        for k, v in report["overall"].items()
        if v["grounded_claim_f1"]["mean"] != 1
    }
    assert all(
        v["grounded_claim_f1"]["mean"] == 1 for v in report["overall"].values()
    ), {"failed_repeats": failed, "failed_means": means}
    # A missing repeat is excluded by a macro mean, so test all 18 as well.
    assert not failed, failed
    assert len(report["paired"]) == 24
    assert (export(report, root) / "results.csv").is_file()
    file = save_json(data, tmp_path / "data.json")
    assert main(["score", "--runs", str(root), "--dataset", str(file)]) == 0
    assert main(["validate-benchmark", "--dataset", str(file)]) == 0
    save_json({}, first)
    with pytest.raises(ValueError, match="digest"):
        evaluate(data, root)


def test_oracle_and_judgment(tmp_path, smoke_config):
    doc, q = sample()
    data = snapshot([doc], [q], "1", "1")
    root = tmp_path / "diagnostic"
    opts = dict(generator=Fixture(), counter=Estimate())
    with pytest.raises(ValueError):
        execute(data, smoke_config, Settings(smoke=True), ["oracle"], root, **opts)
    execute(
        data,
        smoke_config,
        Settings(smoke=True),
        ["oracle", "llm_only"],
        root,
        diagnostic=True,
        **opts,
    )
    oracle = load_json(next(root.glob("raw/*oracle*")))
    assert oracle["diagnostic"] and "retrieval" not in oracle
    assert "recall@5" not in evaluate(data, root)["overall"]["oracle"]
    decision = dict(
        semantic_correct=True,
        citation_correct=True,
        evidence_support=False,
        complementary=True,
        reason="fixture",
        gold_claim_id="c",
    )
    judgment = dict(
        artifact_hash=digest(oracle), claims=dict(a=decision), reviewer_id="reader"
    )
    metrics, _ = score(q, oracle, {"d": doc}, "human", judgment)
    assert metrics["grounded_claim_f1"] == 0 and metrics["claim_f1"] == 1
    duplicate = deepcopy(oracle)
    duplicate["response"]["claims"].append(
        dict(oracle["response"]["claims"][0], claim_id="duplicate")
    )
    metrics, _ = score(q, duplicate, {"d": doc})
    assert metrics["grounded_claim_f1"] == pytest.approx(2 / 3)
    assert alpha([dict(a=0, b=0), dict(a=1, b=1)])["alpha"] == 1
    assert alpha([dict(a=1)])["alpha"] is None


def test_independent_repeat_failure(tmp_path, smoke_config):
    doc, q = sample()
    data = snapshot([doc], [q], "1", "1")
    cfg = replace(Settings(smoke=True), retries=1)

    class Failing:
        def generate_json(self, *args):
            raise TimeoutError("do not expose")

    root = execute(
        data,
        smoke_config,
        cfg,
        ["B1"],
        tmp_path / "fails",
        generator=Failing(),
        counter=Estimate(),
    )
    report = evaluate(data, root)
    assert report["overall"]["B1"]["grounded_claim_f1"]["missing"] == 1
    assert report["overall"]["B1"]["system_failure_rate"]["mean"] == 1


def test_blinded_human_packets_and_incomplete_assignments(tmp_path, smoke_config):
    from codal_rag.evaluation.packets import packets, reconcile

    doc, q = sample()
    data = snapshot([doc], [q], "1", "1")
    root = execute(
        data,
        smoke_config,
        Settings(smoke=True),
        ["P2"],
        tmp_path / "run",
        generator=Fixture(),
        counter=Estimate(),
    )
    file = packets(data, root, tmp_path / "packet")
    assert '"method"' not in file.read_text(encoding="utf-8")
    items = load_json(file)
    key = load_json(file.with_name("private-key.json"))
    with pytest.raises(ValueError):
        reconcile(key, items)
    items[0]["reviewer_id"] = "synthetic"
    items[0]["claims"]["a"]["decision"].update(
        gold_claim_id="c",
        semantic_correct=True,
        evidence_support=True,
        citation_correct=True,
        complementary=True,
        reason="fixture",
    )
    adjudications = reconcile(key, items)
    report = evaluate(data, root, mode="human", judgments=adjudications)
    assert report["overall"]["P2"]["grounded_claim_f1"]["mean"] == 1


def test_preparation_budget_and_typed_settings():
    for kw in (
        dict(top_k=True),
        dict(input_price=float("nan")),
        dict(smoke="false"),
        dict(max_candidates=1),
    ):
        with pytest.raises(ValueError):
            Settings(**kw)
