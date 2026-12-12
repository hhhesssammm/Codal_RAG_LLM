"""Contract checks use synthetic data only. No official records created."""

from dataclasses import replace
import pytest
from codal_rag.experiments.freeze import (
    freeze,
    verify_freeze,
    register,
    prompts,
    selection_result,
)
from codal_rag.experiments.registry import Settings, PROFILES
from codal_rag.pipelines.research import package_fingerprint
from codal_rag.benchmark.schema import snapshot
from codal_rag.storage.json_io import save_json, load_json
from tests.unit.test_studio import sample
from dataclasses import asdict


def test_freeze_is_exclusive_and_rejects_synthetic(tmp_path, smoke_config):
    doc, q = sample()
    data = snapshot([doc], [q], "1", "1")
    src = save_json({}, tmp_path / "input.json")
    with pytest.raises(ValueError, match="proposal"):
        freeze(
            tmp_path,
            data,
            smoke_config,
            Settings(),
            audit=src,
            selection=src,
            decision=src,
        )
    with pytest.raises(ValueError, match="freeze"):
        verify_freeze(tmp_path, data, smoke_config, Settings())


def test_registration_chain(tmp_path):
    study = tmp_path / "study"
    first = tmp_path / "test1"
    new = tmp_path / "test2"
    frozen = {"hash": "test"}
    item = register(study, frozen, first, resume=False)
    assert register(study, frozen, first, resume=True) == item
    with pytest.raises(ValueError):
        register(study, frozen, new, resume=False)
    save_json(
        dict(run_id="r", state="interrupted", spec=dict(registration=item)),
        first / "run.json",
    )
    next_run = register(
        study, frozen, new, resume=False, reason="synthetic interruption"
    )
    assert next_run["previous"]["state"] == "interrupted"
    assert load_json(study / "registrations" / "000001.json") == item
    with pytest.raises(ValueError):
        register(study, frozen, first, resume=True)


def test_select_only_development_scores(monkeypatch):
    cfg = Settings(embedding_revision="rev")
    data = dict(
        dataset_hash="fixture",
        questions=[dict(question_id="dev", split="development", answerability=True)],
    )
    models = {
        name: dict(
            profile=replace(cfg, embedding=name).profile(),
            mean_recall_at_5=1,
            scores={arm: {"dev": 1} for arm in ("B1", "P1")},
        )
        for name in PROFILES
    }
    result = dict(
        settings=asdict(cfg),
        n=1,
        models=models,
        eligible=list(models),
        dataset_hash="fixture",
        split="development",
        code=package_fingerprint(),
        version="selection/1",
    )
    assert selection_result(data, cfg, result)["selected"] == cfg.profile()
    for change in (dict(chunk_tokens=400), dict(embedding_revision="changed")):
        with pytest.raises(ValueError):
            selection_result(data, replace(cfg, **change), result)
    models[cfg.embedding]["scores"]["B1"]["test"] = 1
    with pytest.raises(ValueError):
        selection_result(data, cfg, result)
    original = prompts()
    monkeypatch.setattr("codal_rag.pipelines.trial.SYSTEM", "changed")
    assert prompts() != original
