from dataclasses import replace
import json
import os
from pathlib import Path
import sys

import pytest

from codal_rag.benchmark.catalog import context_for
from codal_rag.benchmark.integration import (
    CODAL,
    CONTEXT,
    DERIVED,
    SHARED,
    SUPPLIED,
    THESIS,
    Selection,
    settings,
)
from codal_rag.cli import main
from codal_rag.config import ConfigurationError, load_config, load_local_env
from codal_rag.experiments.manager import read_record
from codal_rag.experiments.preview import OfflineServices, fixture, preview
from codal_rag.experiments.registry import REGISTRY
from codal_rag.extraction.tokens import Estimate
from codal_rag.pipelines.trial import supplied_trial
from codal_rag.storage.json_io import load_json, save_json
from tests.conftest import clear_runtime_environment

FB = Selection("financebench", SHARED, "OPEN_SOURCE", "metadata360")
CTX = Selection("finlfqa", SUPPLIED, "validation")
POOL = Selection("finlfqa", DERIVED, "validation")
APP = Path(__file__).parents[2] / "apps" / "streamlit_app.py"


def test_contaminated_runtime_environment(monkeypatch):
    assert not any(k.upper().startswith(("CODAL_", "OPENAI_")) for k in os.environ)
    env = {
        "CODAL_DATA_DIR": "local/unrelated",
        "CODAL_TOP_K": "20",
        "CODAL_EMBEDDING_BATCH_SIZE": "64",
        "CODAL_UI_DOCUMENT_ROOT": "local/other",
        "CODAL_BENCHMARK_RUNTIME": "local/snapshot",
        "CODAL_LLM_MODEL": "live",
        "CODAL_EGAR_ENABLED": "true",
        "OPENAI_API_KEY": "unrelated",
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert load_config().data_dir == "local/unrelated"
    clear_runtime_environment(monkeypatch)
    assert load_config() == load_config(environ={})
    assert not set(env).intersection(os.environ)


def test_opt_in_dotenv_precedence_and_no_secret_export(tmp_path, monkeypatch, capsys):
    path = tmp_path / ".env"
    monkeypatch.chdir(tmp_path)
    yaml = tmp_path / "app.yaml"
    yaml.write_text("data_dir: yaml\ntop_k: 7\n", encoding="utf-8")
    secret = "test-key-never-render"
    path.write_text(
        f"# local\nCODAL_LLM_API_KEY='{secret}'\nCODAL_LLM_MODEL=demo\n"
        "CODAL_DATA_DIR=file\nCODAL_PROJECT_ROOT=.\n",
        encoding="utf-8",
    )
    assert not load_config().llm.api_key
    monkeypatch.setenv("CODAL_DATA_DIR", "shell")
    for k in ("CODAL_LLM_API_KEY", "CODAL_LLM_MODEL", "CODAL_PROJECT_ROOT"):
        monkeypatch.setenv(k, "")
        monkeypatch.delenv(k)
    assert (
        main(["--env-file", ".env", "--config", str(yaml), "--top-k", "8", "config"])
        == 0
    )
    captured = capsys.readouterr()
    assert secret not in captured.out + captured.err
    resolved = json.loads(captured.out)
    assert resolved["top_k"] == 8 and resolved["data_dir"] == "shell"
    assert resolved["llm"]["model"] == "demo" and load_config().llm.api_key == secret
    assert secret not in repr(load_config())
    path.write_text(f"CODAL_LLM_MODEL=other\nBAD={secret}", encoding="utf-8")
    with pytest.raises(ConfigurationError) as e:
        load_local_env(path)
    assert secret not in str(e.value)
    assert (
        main(["--env-file", str(path), "config"]) == 2
        and secret not in capsys.readouterr().err
    )


def test_all_arms_reuse_indexes_and_safe_providers(tmp_path, monkeypatch, caplog):
    secret = "test-provider-credential"
    monkeypatch.setenv("OPENAI_API_KEY", secret)
    monkeypatch.setenv("CODAL_LLM_BASE_URL", "https://invalid.test/?token=" + secret)

    def denied(*a, **kw):
        pytest.fail("A live service should never be constructed")

    monkeypatch.setattr("codal_rag.experiments.manager.make_client", denied)
    monkeypatch.setattr("codal_rag.retrieval.thesis.CrossEncoder", denied)
    prompts = []
    original = OfflineServices.generate_json

    def spy(self, system, user):
        prompts.append((system, user))
        return original(self, system, user)

    monkeypatch.setattr(OfflineServices, "generate_json", spy)
    root = preview(FB, list(REGISTRY), tmp_path / "run", original_id="demo-en-1")
    run = load_json(root / "run.json")
    assert run["total"] == len(run["tasks"]) == 13 and run["state"] == "complete"
    assert not run["spec"]["official"] and run["spec"]["synthetic"]
    assert run["spec"]["settings"]["embedding"] == "smoke-hash-v1"
    assert run["spec"]["integration"]["services"]["provider_calls"] == 0
    assert len(run["preparation"]) == 5
    results = {e["method"]: read_record(root, e) for e in run["tasks"].values()}
    for record in results.values():
        assert record["runtime"] == run["spec"]["integration"]
        assert (
            record["ranking"]
            and record["iterations"]
            and record["response"]["status"] != "system_failure"
        )
        assert all("embedding_text" not in hit["chunk"] for hit in record["ranking"])
    assert results["B3"]["retrieval"]["rerank_pairs"]
    assert results["B4"]["retrieval"]["predicted_scope"]["document_ids"] == [
        "NEX-2023",
        "ORB-2023",
    ]
    assert results["E1"]["iterations"][0]["review"]
    for k in ("E2", "E3"):
        assert results[k]["iterations"][0]["queries"]
        assert results[k]["index_hash"] and results[k]["effective_scope"][
            "document_ids"
        ] == ["NEX-2023", "ORB-2023"]

    def boundaries(name):
        return {
            h["chunk"]["chunk_id"]: h["chunk"]["source_spans"]
            for h in results[name]["ranking"]
        }

    assert boundaries("A1") == boundaries("P2")
    assert all(not h["chunk"]["heading_path"] for h in results["A1"]["ranking"])
    assert any(h["chunk"]["heading_path"] for h in results["P2"]["ranking"])
    assert any("Respond in English" in s for s, _ in prompts)
    assert any("Index an English" in s for s, _ in prompts)
    assert any("English financial evidence" in s for s, _ in prompts)
    serialized = (
        caplog.text
        + repr(prompts)
        + "".join(p.read_text(encoding="utf-8") for p in tmp_path.rglob("*.json"))
    )
    for name in (
        secret,
        "gold_claims",
        "reference_answer",
        "answerability",
        "evidence_text",
        "overlap-labels",
    ):
        assert name not in serialized


def test_supplied_does_not_index_or_truncate(tmp_path, monkeypatch):
    def denied(*a, **kw):
        pytest.fail("Supplied context must bypass the index")

    monkeypatch.setattr("codal_rag.experiments.manager.Corpus", denied)
    captured = []

    def mock(self, system, user):
        captured.append(json.loads(user))
        return {"answer": "Demo."}

    monkeypatch.setattr(OfflineServices, "generate_json", mock)
    root = preview(CTX, [CONTEXT], tmp_path / "supplied", original_id=0)
    run = load_json(root / "run.json")
    assert run["preparation"] == {}
    (task,) = run["tasks"].values()
    record = read_record(root, task)
    assert task["qid"] == 0 and record["retrieval"] is None and not record["ranking"]
    assert (
        record["stop"] == "supplied_context" and record["response"]["answer"] == "Demo."
    )
    assert list(captured[0]) == ["question", "context"]
    assert [c["ticker"] for c in captured[0]["context"]] == ["NEX", "ORB"]
    assert captured[0]["context"][0]["paragraphs"][1] == ""
    sample = context_for(fixture(CTX), 0)
    failed = supplied_trial(
        dict(question_id=0, question_text="demo", companies=sample["companies"]),
        replace(settings(), evidence_tokens=1),
        OfflineServices(),
        Estimate(),
    )
    assert failed["stop"] == "context_budget" and len(captured) == 1
    with pytest.raises(ValueError):
        preview(CTX, ["B1"], tmp_path / "wrong")
    with pytest.raises(ValueError):
        preview(CTX, [CONTEXT], tmp_path / "wrong", retrieval_only=True)


def test_recovery_rejects_cross_corpus_and_tamper(tmp_path):
    root = tmp_path / "runs"
    methods = ["P2", "A1"]

    def execute(s=FB, **opts):
        return preview(s, methods, root, retrieval_only=True, **opts)

    execute(cancel=lambda: len(list(root.glob("raw/*.json"))) == 1)
    (first,) = (root / "raw").glob("*.json")
    original = first.read_bytes()
    with pytest.raises(ValueError, match="mismatch"):
        execute(replace(FB, corpus="notebook84"), resume=True)
    with pytest.raises(ValueError, match="mismatch"):
        execute(Selection(CODAL, THESIS, "development"), resume=True)
    save_json({}, first)
    with pytest.raises(ValueError, match="digest"):
        execute(resume=True)
    first.write_bytes(original)
    execute(resume=True)
    run = load_json(root / "run.json")
    assert len(run["tasks"]) == 4 and first.read_bytes() == original
    for task in run["tasks"].values():
        r = read_record(root, task)
        assert r["stop"] == "retrieval_only" and r["operational"]["llm_calls"] == 0


@pytest.mark.parametrize(
    "selection,name", [(POOL, "B2"), (Selection(CODAL, THESIS, "development"), "P2")]
)
def test_streams_are_separate(tmp_path, selection, name):
    root = preview(selection, [name], tmp_path / "r")
    run = load_json(root / "run.json")
    assert run["spec"]["integration"]["track"] == selection.track
    for task in run["tasks"].values():
        r = read_record(root, task)
        assert r["context"] and r["stop"] == "standard"
        if selection == POOL:
            assert all(
                not h["chunk"]["heading_path"] and h["chunk"]["year"] is None
                for h in r["context"]
            )


def test_cli_plan_and_locked_arms(capsys, tmp_path):
    assert main(["benchmark", "plan"]) == 0
    assert json.loads(capsys.readouterr().out)["final_slots"] == 55640
    root = tmp_path / "r"
    common = [
        "benchmark",
        "preview",
        "--runs",
        str(root),
        "--dataset",
        "finlfqa",
        "--track",
        DERIVED,
        "--split",
    ]
    assert main(common + ["test", "--methods", "B2"]) == 2
    assert main(common + ["validation", "--methods", "P2"]) == 2
    assert not root.exists()
    assert (
        main(
            common
            + [
                "validation",
                "--methods",
                "B2",
                "--question-id",
                "0",
                "--retrieval-only",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["tasks"] == 1


def test_streamlit_dataset_track_and_blocked_actions(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    secret = "dummy-do-not-print"
    path = tmp_path / ".env"
    path.write_text(f"CODAL_LLM_API_KEY={secret}\n", encoding="utf-8")
    monkeypatch.setenv("CODAL_LLM_API_KEY", "")
    monkeypatch.delenv("CODAL_LLM_API_KEY")
    monkeypatch.setenv("CODAL_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setattr(sys, "argv", [str(APP), "--env-file", str(path)])
    app = AppTest.from_file(str(APP)).run()
    app.radio(key="ci_navigation").set_value("laboratory").run()
    app.radio(key="lab_workspace").set_value("benchmarks").run()
    assert not app.exception and not app.error
    app.selectbox(key="bm_dataset").select("financebench").run()
    app.selectbox(key="bm_pool").select("metadata360").run()
    app.selectbox(key="bm_method_primary").select("P2").run()
    app.button(key="bm_preview").click().run()
    assert app.success and not app.exception and not app.error
    app.radio(key="bm_group").set_value("EGAR").run()
    app.selectbox(key="bm_method_EGAR").select("E3").run()
    app.checkbox(key="bm_only").uncheck().run()
    app.button(key="bm_preview").click().run()
    assert app.success and secret not in str(app._tree) and secret not in str(app.json)
    app.selectbox(key="bm_dataset").select("finlfqa").run()
    assert app.selectbox(key="bm_track_finlfqa").value == SUPPLIED
    app.button(key="bm_preview").click().run()
    assert app.success and not app.exception
    app.selectbox(key="bm_track_finlfqa").select(DERIVED).run()
    app.radio(key="bm_group").set_value("primary").run()
    app.selectbox(key="bm_method_primary").select("B2").run()
    assert not app.button(key="bm_preview").disabled
    app.selectbox(key="bm_method_primary").select("P2").run()
    assert app.warning and app.button(key="bm_preview").disabled
    app.selectbox(key="bm_split_finlfqa").select("test").run()
    assert app.warning and not app.button and not app.exception
    app.selectbox(key="bm_split_finlfqa").select("validation").run()
    app.selectbox(key="bm_track_finlfqa").select("diagnostic.oracle").run()
    assert app.warning and not app.button
