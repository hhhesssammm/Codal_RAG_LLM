from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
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
            errno=record.get("errno"),
            winerror=record.get("winerror"),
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


def test_b5_windows_cache_path_and_isolation(tmp_path, smoke_config, monkeypatch):
    """Emulate a 94-character pytest root with legacy Windows path limits."""
    doc, q = sample()
    data = snapshot([doc], [q], "1", "1")
    cfg = Settings(smoke=True, repeats=2)
    real_replace = os.replace
    writes = []

    def bounded_replace(source, dest):
        if ".metadata" in Path(dest).parts:
            for path in (source, dest):
                # Include the separator. Keep the test independent of the host's
                # temporary directory and whether Windows long paths are enabled.
                if 94 + 1 + len(str(Path(path).relative_to(tmp_path))) >= 260:
                    raise FileNotFoundError(2, "simulated path limit")
            writes.append(Path(dest))
        return real_replace(source, dest)

    monkeypatch.setattr(os, "replace", bounded_replace)

    def run(name, app, dataset):
        root = execute(
            dataset,
            app,
            cfg,
            ["B5"],
            tmp_path / name,
            generator=Fixture(),
            counter=Estimate(),
        )
        checks = list(checkpoint_diagnostics(root, evaluate(dataset, root)))
        assert len(checks) == 2
        assert all(c["f1"] == 1 and not c["failure"] for c in checks), checks

    run("initial", smoke_config, data)
    run("warm", smoke_config, data)
    assert len(writes) == 1
    other = replace(smoke_config.llm, base_url="https://other.invalid")
    run("provider", replace(smoke_config, llm=other), data)
    # A second document changes split identity without changing the first chunk.
    from codal_rag.documents.canonical import build
    from tests.unit.test_documents import META

    extra = build(dict(META, document_id="other"), [(1, "سند دیگر")])
    run("corpus", smoke_config, snapshot([doc, extra], [q], "2", "2"))
    assert len(set(writes)) == len(writes) == 4
    for path in writes:
        assert path.parent == tmp_path / ".metadata"
        assert path.stem == digest(load_json(path)["config"])


def test_b5_cache_io_error_stays_a_system_failure(tmp_path, smoke_config, monkeypatch):
    doc, q = sample()
    data = snapshot([doc], [q], "1", "1")
    real_replace = os.replace

    def missing(source, dest):
        if ".metadata" in Path(dest).parts:
            raise FileNotFoundError(2, "private path must not be logged")
        return real_replace(source, dest)

    monkeypatch.setattr(os, "replace", missing)
    root = execute(
        data,
        smoke_config,
        Settings(smoke=True, repeats=2),
        ["B1", "B5"],
        tmp_path / "run",
        generator=Fixture(),
        counter=Estimate(),
    )
    report = evaluate(data, root)
    checks = list(checkpoint_diagnostics(root, report))
    failed = [c for c in checks if c["f1"] != 1 or c["failure"]]
    assert [c["task"] for c in failed] == ["0-B5-q", "1-B5-q"]
    assert report["overall"]["B5"]["grounded_claim_f1"]["mean"] == 0
    for c in failed:
        assert c["f1"] == 0 and c["failure"] == 1
        assert c["status"] == "system_failure"
        assert c["stop"] == "preparation_or_diagnostic_failure"
        assert c["error"] == "FileNotFoundError" and c["errno"] == 2
        assert not c["ranking"] and not c["claims"] and not c["context"]
        assert c["complete"] is None
    assert all(
        "private path" not in p.read_text(encoding="utf-8")
        for p in root.rglob("*.json")
    )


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
    outcome = report["overall"]["B1"]["grounded_claim_f1"]
    assert outcome["missing"] == 0 and outcome["zeros"] == outcome["n"] == 1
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


def test_persian_artifacts_round_trip(tmp_path):
    import csv

    text = "گزارش سال ۱۴۰۳، درآمد و هزینه\u200cها"
    record = dict(
        task="0-B1-q",
        method="B1",
        id="q",
        basis="deterministic",
        annotation_status="draft",
        company_id="co",
        industry=text,
        type="fixture",
        error=None,
        metrics={},
    )
    report = {"rows": [record]}
    output = export(report, tmp_path / "پژوهش")
    assert load_json(output / "report.json") == report
    assert text.encode("utf-8") in (output / "report.json").read_bytes()
    with (output / "results.csv").open(encoding="utf-8-sig", newline="") as src:
        row = next(csv.DictReader(src))
    assert row["industry"] == text and row["task"] == record["task"]
