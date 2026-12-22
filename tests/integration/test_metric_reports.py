import csv
import io
import json
from pathlib import Path

import pytest

from codal_rag.benchmark.integration import (
    Selection,
    SUPPLIED,
    CONTEXT,
    DERIVED,
    SHARED,
    THESIS,
    CODAL,
)
from codal_rag.benchmark.schema import snapshot
from codal_rag.cli import main
from codal_rag.experiments.manager import execute
from codal_rag.experiments.preview import OfflineServices, preview
from codal_rag.experiments.registry import REGISTRY, Settings
from codal_rag.experiments.report import rescore, metric_csv, export
from codal_rag.extraction.tokens import Estimate
from codal_rag.storage.json_io import digest, load_json, save_json
from tests.integration.test_thesis import Fixture
from tests.unit.test_studio import sample

FB = Selection("financebench", SHARED, "OPEN_SOURCE", "notebook84")
FL = Selection("finlfqa", SUPPLIED, "validation")
POOL = Selection("finlfqa", DERIVED, "validation")
APP = Path(__file__).parents[2] / "apps" / "streamlit_app.py"


def denied(*a, **kw):
    pytest.fail("No run, index, provider or generated code belongs in rescoring")


def test_saved_all_methods_read_only_no_secrets(tmp_path, monkeypatch):
    root = tmp_path / "run"
    with monkeypatch.context() as runtime:
        runtime.setenv("CODAL_LLM_API_KEY", "never-in-export")
        runtime.setattr("codal_rag.evaluation.fixtures.references", denied)
        preview(FB, list(REGISTRY), root)
    monkeypatch.setenv("OPENAI_API_KEY", "never-in-export")
    before = {p: p.read_bytes() for p in root.rglob("*.json")}
    for path in (
        "codal_rag.experiments.manager.make_client",
        "codal_rag.experiments.manager.Corpus",
        "codal_rag.experiments.preview.preview",
        "codal_rag.experiments.preview.OfflineServices.generate_json",
        "codal_rag.evaluation.semantic.SemanticEvaluator.pinned_local",
    ):
        monkeypatch.setattr(path, denied)
    report = rescore(root)
    assert report == rescore(root)
    assert report["status"] == "synthetic" and not report["official"]
    assert set(report["overall"]) == set(REGISTRY) and len(report["rows"]) == 26
    assert {p: p.read_bytes() for p in root.rglob("*.json")} == before
    assert all(
        r["states"]["fb.correct"] == "unavailable"
        and r["states"]["fl.evidence_f1"] == "inapplicable"
        for r in report["rows"]
    )
    saved = export(report, tmp_path)
    assert load_json(saved / "report.json") == report
    content = (saved / "results.csv").read_bytes()
    assert content == metric_csv(report)
    table = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    assert len(table) == 26 * len(report["definitions"])
    for secret in (
        "never-in-export",
        "Nexa USD",
        "reference_answer",
        "gold_evidence",
        "source_spans",
        "query_text",
        "runtime_hash",
    ):
        assert secret not in content.decode() and secret not in json.dumps(report)
    assert any(r["state"] == "scored" and float(r["value"]) == 0 for r in table)
    assert all(r["value"] == "" for r in table if r["state"] != "scored")
    for opts in (
        dict(method="supplied-context"),
        dict(repeat=1),
        dict(repeat=False),
        dict(selected=["bad"]),
        dict(selected=[]),
        dict(selected=["rougeL", "rougeL"]),
    ):
        with pytest.raises(ValueError):
            rescore(root, **opts)


def test_failed_missing_and_retrieval_only_denominators(tmp_path, monkeypatch):
    def fail(*a, **kw):
        raise RuntimeError("never-in-export")

    monkeypatch.setattr(OfflineServices, "generate_json", fail)
    root = tmp_path / "run"
    preview(FB, ["B1"], root, cancel=lambda: len(list(root.glob("raw/*.json"))) == 1)
    report = rescore(root, selected=["token_f1", "fb.correct"])
    summary = report["by_repeat"]["B1"]["0"]
    assert summary["observations"] == {"failed": 1, "missing": 1}
    v = summary["metrics"]["token_f1"]
    assert v["n"] == v["zeros"] == v["coverage"] == 0 and v["planned"] == 2
    assert v["missing"] == v["failed"] == 1 and v["mean"] is None
    assert len(report["missing_observations"]) == 1
    assert "never-in-export" not in repr(report)
    root = preview(
        POOL, ["B2"], tmp_path / "derived", retrieval_only=True, original_id=0
    )
    report = rescore(root)
    (row,) = report["rows"]
    assert row["observation"] == "not_generated"
    assert (
        row["states"]["exact_match"] == row["states"]["document.mrr"] == "inapplicable"
    )
    assert row["states"]["passage.recall@5"] == "scored"
    assert row["states"]["fl.evidence_f1"] == "inapplicable"


def test_corrupt_mixed_unknown_and_held_out_rejected(tmp_path):
    root = preview(FB, ["B2"], tmp_path / "preview")
    manifest = root / "run.json"
    initial = manifest.read_bytes()

    def change(callback):
        run = json.loads(initial)
        callback(run)
        save_json(run, manifest)
        with pytest.raises(ValueError):
            rescore(root)

    change(lambda run: run["spec"].update(synthetic=False))
    change(lambda run: run["spec"]["integration"].update(corpus="metadata360"))
    change(lambda run: run["spec"].update(dataset_hash="unknown"))
    change(lambda run: run["spec"].update(split="test"))
    change(lambda run: run["tasks"].update({"0-B2-unknown": {}}))
    change(lambda run: next(iter(run["tasks"].values())).update(runtime_hash="x"))
    change(lambda run: next(iter(run["tasks"].values())).update(path="../run.json"))
    manifest.write_bytes(initial)
    run = load_json(manifest)
    task = next(iter(run["tasks"].values()))
    path = root / task["path"]
    record = load_json(path)
    record["ranking"][0]["chunk"]["source_spans"][0]["block_id"] = "unknown"
    save_json(record, path)
    with pytest.raises(ValueError, match="digest"):
        rescore(root)
    task["sha"] = digest(record)
    save_json(run, manifest)
    with pytest.raises(ValueError, match="coordinates"):
        rescore(root)


def test_supplied_cli_and_nonretrieval_reports(tmp_path, capsys):
    root = preview(FL, [CONTEXT], tmp_path / "ctx")
    args = [
        "benchmark",
        "rescore",
        "--runs",
        str(root),
        "--output",
        str(tmp_path / "out"),
    ]
    assert main(args + ["--method", "B2"]) == 2 and not (tmp_path / "out").exists()
    assert (
        main(
            args
            + [
                "--method",
                CONTEXT,
                "--repeat",
                "0",
                "--metrics",
                "fl.rougeL_stemmed",
                "rougeLsum",
                "span.mrr",
                "fl.code_recall",
            ]
        )
        == 0
    )
    report = load_json(
        Path(json.loads(capsys.readouterr().out)["output"]) / "report.json"
    )
    assert (
        report["identity"]["track"] == SUPPLIED
        and report["upstream"]["correction"] == "finlfqa-id-aligned/1"
    )
    a, b = report["rows"]
    assert a["id"] == 0 and b["id"] == 1
    assert a["states"]["fl.rougeL_stemmed"] == "scored"
    assert (
        a["states"]["span.mrr"] == "inapplicable"
        and a["states"]["fl.code_recall"] == "unavailable"
    )
    assert (
        a["states"]["rougeLsum"] == "scored"
        and b["states"]["rougeLsum"] == "inapplicable"
    )
    v = report["overall"][CONTEXT]["rougeLsum"]
    assert v["n"] == 1 and v["planned"] == 2 and v["coverage"] == 0.5
    assert main(["benchmark", "metrics"]) == 0
    assert "fl.knowledge_recall" in json.loads(capsys.readouterr().out)["metrics"]


def test_native_synthetic_codals_preserve_repeats_and_review_gate(
    tmp_path, smoke_config
):
    doc, q = sample()
    data = snapshot([doc], [q], "1", "1")
    cfg = Settings(smoke=True, repeats=2)
    root = execute(
        data,
        smoke_config,
        cfg,
        ["B2"],
        tmp_path / "native",
        generator=Fixture(),
        counter=Estimate(),
    )
    report = rescore(root, snapshot=data)
    assert report["identity"]["track"] == THESIS
    assert len(report["rows"]) == 2 and report["overall"]["B2"]["token_f1"]["n"] == 1
    assert set(report["by_repeat"]["B2"]) == {"0", "1"}
    assert report["by_repeat"]["B2"]["1"]["metrics"]["exact_match"]["mean"] == 1
    assert report["rows"][0]["states"]["span.mrr"] == "unavailable"
    assert len(rescore(root, snapshot=data, repeat=1)["rows"]) == 1
    with pytest.raises(ValueError):
        rescore(root, snapshot=snapshot([doc], [q], "other", "1"))
    with pytest.raises(ValueError):
        rescore(root, snapshot=snapshot([doc], [dict(q, synthetic=False)], "1", "1"))
    other = preview(Selection(CODAL, THESIS, "development"), ["P2"], tmp_path / "codal")
    result = rescore(other)
    assert all(r["states"]["span.mrr"] == "scored" for r in result["rows"])


def test_streamlit_saved_metric_view_and_exports(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("CODAL_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setenv("CODAL_DATA_DIR", "private-data")
    monkeypatch.setenv("OPENAI_API_KEY", "never-in-ui")
    app = AppTest.from_file(str(APP)).run()
    app.radio(key="ci_navigation").set_value("evaluation").run()
    app.radio(key="evaluation_workspace").set_value("metrics").run()
    assert not app.exception and not app.error
    app.selectbox(key="metric_demo").select("FinLFQA · supplied").run()
    app.button(key="metric_create").click().run()
    assert not app.exception and not app.error
    assert app.selectbox(key="metric_method").value == CONTEXT
    assert len(app.get("download_button")) == 2
    app.multiselect(key="metric_names_" + SUPPLIED).set_value(
        ["fl.code_recall", "rougeL", "exact_match"]
    ).run()
    assert len(app.dataframe) >= 3 and not app.exception and not app.error
    assert "never-in-ui" not in str(app._tree)
    app.selectbox(key="metric_demo").select("FinanceBench · notebook84").run()
    app.button(key="metric_create").click().run()
    assert not app.exception and not app.error
    app.selectbox(key="metric_method").select("E3").run()
    assert app.selectbox(key="metric_repeat").value == 0 and not app.error
    assert "Nexa USD" not in str(app.json)


def test_structured_annotations_private_bound_and_disabled_execution(tmp_path):
    root = preview(FL, [CONTEXT], tmp_path / "provided", original_id=0)
    r = rescore(root)["rows"][0]
    entry = dict(
        task=r["task"],
        artifact_hash=r["prediction_hash"],
        fields=dict(numbers=[12, 11], evidence={"NEX": [0], "ORB": [0]}),
    )
    report = rescore(root, annotations=[entry])
    values = report["rows"][0]["metrics"]
    assert values["fl.numerical_f1"] == values["fl.evidence_f1"] == 1
    assert report["annotations_hash"] and values["fl.code_recall"] is None
    for bad in (
        [entry, entry],
        [dict(entry, artifact_hash="stale")],
        [dict(entry, task="unknown")],
        [dict(entry, fields={"code": "raise RuntimeError()"})],
        [dict(entry, fields={"answer": "change"})],
    ):
        with pytest.raises(ValueError):
            rescore(root, annotations=bad)
    root = preview(FB, ["B1"], tmp_path / "shared")
    r = rescore(root)["rows"][0]
    label = dict(
        task=r["task"],
        artifact_hash=r["prediction_hash"],
        fields=dict(
            label="failure_to_answer",
            basis="human",
            reviewer_id="synthetic-reviewer-only",
        ),
    )
    report = rescore(root, annotations=[label])
    assert "synthetic-reviewer-only" not in repr(report)
    assert report["overall"]["B1"]["fb.failure_to_answer"] == dict(
        n=1, mean=1, coverage=0.5, planned=2
    )
    assert report["overall"]["B1"]["fb.correct"]["mean"] == 0
    assert report["rows"][1]["states"]["fb.correct"] == "unavailable"
