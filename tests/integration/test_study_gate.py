"""Ephemeral contract doubles only. No human, model, conversion or thesis results."""

from copy import deepcopy
from dataclasses import replace, asdict
import pytest
from codal_rag.benchmark.schema import snapshot, validate
from codal_rag.documents.canonical import build, span
from codal_rag.documents.audit import conversion_report, verify_report, CONVERTERS
from codal_rag.documents.ingestion import Archive, Markdown
from codal_rag.experiments.manager import execute
from codal_rag.experiments.freeze import freeze, verify_freeze
from codal_rag.experiments.registry import PRIMARY, PROFILES, Settings
from codal_rag.pipelines.research import package_fingerprint
from codal_rag.storage.json_io import save_json, digest, load_json
from tests.unit.test_studio import sample
from tests.unit.test_documents import META, TEXT


def pages(docs):
    selected = []
    for i, doc in enumerate(docs):
        row = dict(
            source_hash=doc["metadata"]["source_hash"],
            stratum="table" if i % 2 else "text",
            page_number=1,
            headings={"الف": 1, "ب": 2},
            source_location="fixture page 1",
            text="الف\u200cب",
            cells={},
        )
        if i % 2:
            row["cells"] = {
                str(j): dict(
                    value="(۳)",
                    negative=True,
                    unit="ریال",
                    period="1403",
                    row=j,
                    column=1,
                    source_location="fixture",
                )
                for j in (1, 2)
            }
        selected.append(row)
    ref = dict(
        pages=selected,
        synthetic=True,
        annotator="fixture",
        human_reviewed=True,
        annotation_version="fixture",
        absent_strata={"scanned": "no scans in fixture"},
    )
    outputs = {
        k: dict(
            version="fixture", pages=[dict(deepcopy(r), errors=[]) for r in selected]
        )
        for k in CONVERTERS
    }
    decision = dict(
        status="approved",
        selected="docling",
        reviewer="fixture",
        reason="contract only",
    )
    return ref, outputs, decision


def reports():
    docs = []
    for company in range(20):
        for year in range(1401, 1404):
            i = len(docs)
            m = dict(
                META,
                company_id=f"co{company}",
                document_id=f"d{i}",
                industry=str(company // 4),
                split="development" if company % 4 == 0 else "test",
                financial_year=str(year),
                source_hash=digest(["synthetic", i]),
                converter="docling",
                converter_version="fixture",
            )
            docs.append(build(m, [(1, TEXT)]))
    return docs


def test_paired_page_audit():
    docs = reports()
    ref, outputs, decision = pages(docs)
    modified = outputs["pymupdf4llm"]["pages"][1]
    modified.update(
        text="الفب",
        headings={"الف": 2},
        errors=["rtl", "zwnj", "digits", "unit_inheritance"],
    )
    modified["cells"]["1"].update(unit=None, negative=False, row=3)
    report = conversion_report(ref, outputs, docs, decision)
    row = report["scores"]["pymupdf4llm"]
    assert row["metrics"]["cer"]["value"] > 0
    assert row["errors"]["rtl"] == row["errors"]["unit_inheritance"] == 1
    for field in (
        "heading_level_accuracy",
        "heading_f1",
        "negative",
        "unit",
        "alignment",
    ):
        assert row["metrics"][field]["value"] < 1
    assert report["strata"] == {"table": 30, "text": 30}
    with pytest.raises(ValueError, match="non-synthetic"):
        verify_report(report, docs)
    outputs["docling"]["pages"].pop()
    assert not conversion_report(ref, outputs, docs, dict(status="pending"))["complete"]
    with pytest.raises(ValueError, match="incomplete"):
        conversion_report(ref, outputs, docs, decision)
    with pytest.raises(ValueError, match="60"):
        conversion_report(dict(ref, pages=ref["pages"][:59]), outputs, docs, decision)


@pytest.mark.parametrize("bad", ["hash", "page", "version", "stratum", "exception"])
def test_conversion_drift(bad):
    docs = reports()
    ref, outputs, decision = pages(docs)
    if bad == "hash":
        docs[0]["metadata"]["source_hash"] = digest("different")
    if bad == "page":
        outputs["docling"]["pages"][0]["page_number"] = 2
    if bad == "version":
        outputs["docling"]["version"] = "changed"
    if bad == "stratum":
        ref["pages"][0]["stratum"] = "unknown"
    if bad == "exception":
        docs[0]["metadata"]["converter"] = "pymupdf4llm"
    with pytest.raises(ValueError):
        conversion_report(ref, outputs, docs, decision)


def test_controlled_correction(tmp_path):
    archive = Archive(tmp_path)
    old = archive.register(TEXT.encode("utf-8"), META, Markdown())
    updated = archive.correct(
        "d",
        [(None, TEXT + "\n\nاصلاح")],
        reviewer="fixture",
        reason="fixture",
        prior_hash=digest(old),
    )
    assert updated["metadata"]["corrections"][0]["previous"] == digest(old)
    assert (
        archive.current() == [updated]
        and load_json(tmp_path / (digest(old) + ".json")) == old
    )
    assert archive.original(old["metadata"]["source_hash"]) == TEXT.encode("utf-8")
    with pytest.raises(ValueError, match="Stale"):
        archive.correct(
            "d",
            [(None, TEXT)],
            reviewer="fixture",
            reason="fixture",
            prior_hash=digest(old),
        )
    archive.db.close()


def contract_double():
    # Exercise proposal-only validation branches inside pytest. All IDs, votes,
    # documents and measurements are synthetic test doubles. Never distribute.
    docs = reports()
    _, q = sample()
    qs = []
    for i in range(260):
        doc = docs[(i % 20) * 3]
        meta = doc["metadata"]
        claim = dict(q["gold_claims"][0], evidence_sets=[[span(doc, doc["blocks"][2])]])
        qs.append(
            dict(
                q,
                question_id=f"fixture{i}",
                company_id=meta["company_id"],
                industry=meta["industry"],
                split=meta["split"],
                annotation_status="frozen",
                reviewer_id="fixture",
                annotation_version=5,
                human_review=True,
                synthetic=False,
                answerability=i < 240,
                gold_claims=[claim] if i < 240 else [],
                reference_answer="متن نمونه" if i < 240 else "",
            )
        )
    for i in range(240, 260):
        doc = docs[(1 + (i % 3)) * 3]["metadata"]
        qs[i].update(
            company_id=doc["company_id"], industry=doc["industry"], split="test"
        )
    return snapshot(docs, qs, "fixture", "fixture", "proposal")


def inputs(tmp_path, data, cfg):
    docs = data["documents"]
    ref, outputs, decision = pages(docs)
    ref["synthetic"] = False  # emulate only the authorization flag in this unit test
    report = conversion_report(ref, outputs, docs, decision)
    ids = [q["question_id"] for q in data["questions"] if q["split"] == "development"]
    scores = {
        name: dict(
            profile=replace(cfg, embedding=name).profile(),
            mean_recall_at_5=1,
            scores={arm: dict.fromkeys(ids, 1) for arm in ("B1", "P1")},
        )
        for name in PROFILES
    }
    selection = dict(
        version="selection/1",
        code=package_fingerprint(),
        dataset_hash=data["dataset_hash"],
        settings=asdict(cfg),
        n=60,
        split="development",
        models=scores,
        eligible=list(scores),
    )
    decision = dict(
        reviewer="fixture",
        reason="contract only",
        basis="human",
        rater_participation="fixture",
    )
    return {
        k: save_json(v, tmp_path / (k + ".json"))
        for k, v in dict(decision=decision, selection=selection, audit=report).items()
    }


def test_gate_and_drift(tmp_path, smoke_config, monkeypatch):
    cfg = Settings(
        embedding_revision="rev", generator_revision="rev", reranker_revision="rev"
    )
    data = contract_double()
    assert validate(data)
    study = tmp_path / "study"
    root = tmp_path / "run"

    def run(**kwargs):
        return execute(
            data,
            smoke_config,
            cfg,
            PRIMARY,
            root,
            split="test",
            allow_test=True,
            study=study,
            **kwargs,
        )

    with pytest.raises(ValueError, match="freeze"):
        run()
    assert not root.exists()
    sources = inputs(tmp_path, data, cfg)
    path = freeze(study, data, smoke_config, cfg, **sources)
    assert (
        verify_freeze(study, data, smoke_config, cfg)["hash"] == load_json(path)["hash"]
    )
    with pytest.raises(FileExistsError):
        freeze(study, data, smoke_config, cfg, **sources)
    for change in (
        dict(embedding_revision="new"),
        dict(generator="changed"),
        dict(chunk_tokens=300),
        dict(tokenizer="new", tokenizer_revision="new"),
        dict(estimate_tokens=True),
    ):
        with pytest.raises(ValueError):
            verify_freeze(study, data, smoke_config, replace(cfg, **change))
    with pytest.raises(ValueError):
        verify_freeze(study, dict(data, dataset_hash="changed"), smoke_config, cfg)
    with monkeypatch.context() as m:
        m.setattr("codal_rag.pipelines.trial.SYSTEM", "drift")
        with pytest.raises(ValueError, match="changed"):
            run()
    original = load_json(sources["audit"])
    save_json(dict(original, complete=False), sources["audit"])
    with pytest.raises(ValueError):
        run()
    save_json(original, sources["audit"])
    with pytest.raises(ValueError, match="nine"):
        execute(
            data,
            smoke_config,
            cfg,
            ["B1"],
            root,
            split="test",
            allow_test=True,
            study=study,
        )
    # Cancel before retrieval. All model constructors are offline doubles.
    for name in ("make_client", "token_counter", "Corpus"):
        monkeypatch.setattr(
            "codal_rag.experiments.manager." + name, lambda *a, **kw: object()
        )
    run(cancel=lambda: True)
    from codal_rag.experiments.report import evaluate

    partial = evaluate(data, root, mode="human", partial=True)
    assert not partial["official"] and partial["partial"]
    assert len(partial["missing_observations"]) == len(PRIMARY) * 200
    assert partial["overall"]["P2"]["grounded_claim_f1"]["missing"] == 180
    frozen = path.read_bytes()
    execute(
        data,
        smoke_config,
        replace(cfg, seed=10),
        ["P2"],
        tmp_path / "dev",
        cancel=lambda: True,
    )
    assert (
        frozen == path.read_bytes()
        and load_json(root / "run.json")["state"] == "cancelled"
    )
    with pytest.raises(ValueError, match="changed|mismatch"):
        execute(
            data,
            smoke_config,
            replace(cfg, seed=10),
            PRIMARY,
            root,
            split="test",
            study=study,
            allow_test=True,
            resume=True,
        )
    run(resume=True, cancel=lambda: True)
    with pytest.raises(ValueError, match="registered"):
        execute(
            data,
            smoke_config,
            cfg,
            PRIMARY,
            tmp_path / "new",
            split="test",
            study=study,
            allow_test=True,
        )
    from codal_rag.experiments.freeze import check_registration

    spec = load_json(root / "run.json")["spec"]
    assert check_registration(root, spec)
    with pytest.raises(ValueError, match="provenance"):
        check_registration(root, dict(spec, methods=["B1"]))
    execute(
        data,
        smoke_config,
        cfg,
        PRIMARY,
        tmp_path / "new",
        split="test",
        study=study,
        allow_test=True,
        rerun_reason="test interruption only",
        cancel=lambda: True,
    )
    assert not check_registration(root, spec)
    with pytest.raises(ValueError, match="superseded"):
        run(resume=True, cancel=lambda: True)


def test_freeze_registers_contrasts_and_both_encoder_revisions(tmp_path, smoke_config):
    from codal_rag.experiments.registry import COMPARISONS

    data = contract_double()
    cfg = Settings(
        embedding_revision="rev",
        generator_revision="rev",
        reranker_revision="rev",
        tokenizer_revision="vocab-rev",
    )
    sources = inputs(tmp_path, data, cfg)
    study = tmp_path / "study"
    path = freeze(study, data, smoke_config, cfg, **sources)
    assert load_json(path)["protocol"]["tokenizer"] == [cfg.generator, "vocab-rev"]
    with pytest.raises(ValueError, match="pinned"):
        verify_freeze(
            study, data, smoke_config, replace(cfg, tokenizer_revision="main")
        )
    plan = load_json(path)["protocol"]["evaluation"]
    assert plan["primary"] == ["B2", "P2"]
    assert plan["comparisons"] == [
        list(pair) for pair in COMPARISONS if set(pair) <= set(PRIMARY)
    ]
    selection = load_json(sources["selection"])
    alternate = next(k for k in PROFILES if k != cfg.embedding)
    selection["models"][alternate]["profile"]["revision"] = "main"
    save_json(selection, sources["selection"])
    with pytest.raises(ValueError, match="development profile"):
        freeze(tmp_path / "new", data, smoke_config, cfg, **sources)
