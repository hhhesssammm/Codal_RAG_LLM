from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace

import pytest

from codal_rag.benchmark.catalog import (
    codal_snapshot,
    context_for,
    markdown_document,
    open_release,
    project_question,
    with_markdown,
)
from codal_rag.benchmark.external.registry import FL, Track
from codal_rag.benchmark.integration import (
    CODAL,
    CONTEXT,
    DATASETS,
    DERIVED,
    EGAR,
    ORACLE,
    PRIMARY,
    SHARED,
    SUPPLIED,
    THESIS,
    Selection,
    plan,
    readiness,
    settings,
    unavailable,
)
from codal_rag.benchmark.schema import snapshot
from codal_rag.experiments.preview import fixture
from codal_rag.experiments.registry import COMPARISONS, REGISTRY
from codal_rag.financial.calculation import (
    number,
    quantities,
    numeric_tokens,
    validate_calculation,
)
from codal_rag.retrieval.scope import egar_scope
from codal_rag.retrieval.thesis import Corpus
from codal_rag.storage.json_io import save_json
from tests.unit.test_studio import sample

FB = Selection("financebench", SHARED, "OPEN_SOURCE", "metadata360")
CTX = Selection("finlfqa", SUPPLIED, "validation")
POOL = Selection("finlfqa", DERIVED, "validation")


def test_conditional_plan_has_no_implicit_arms():
    p = plan()
    assert p["final_slots"] == 55640 and not p["executable_trials"]
    assert p["datasets"]["financebench"] == dict(
        questions=150, primary=6750, exploratory=3000
    )
    assert p["datasets"]["finlfqa"] == dict(
        questions=706, primary=31770, exploratory=14120
    )
    assert (
        p["validation_available"] == 302 and p["optional_validation_repetitions"] == 0
    )
    assert tuple(DATASETS) == (CODAL, "financebench", "finlfqa")
    assert p["comparisons"] == COMPARISONS and ("A1", "P2") in COMPARISONS
    assert len(PRIMARY) == 9 and EGAR == ("E0", "E1", "E2", "E3")
    assert not p["models_enabled"] and not p["scoring"]


@pytest.mark.parametrize(
    "changes",
    [dict(track=DERIVED), dict(split="test"), dict(corpus="none"), dict(dataset=CODAL)],
)
def test_bad_identity_combinations(changes):
    with pytest.raises(ValueError):
        replace(FB, **changes)


@pytest.mark.parametrize(
    "selection",
    [
        replace(POOL, track=Track.FULL.value),
        replace(FB, track=ORACLE),
        replace(FB, track=Track.RESTRICTED.value),
        replace(CTX, split="test"),
    ],
)
def test_closed_conditions(selection):
    with pytest.raises(ValueError):
        fixture(selection)


def test_allowlisted_runtime_enforces_split_stage_and_context():
    row = dict(
        benchmark=FL.name,
        revision=FL.revision,
        track=SUPPLIED,
        split="validation",
        original_id=0,
        stage="answer",
        question="Compare A and B.",
        context={"A": ["1", "", "3"], "B": ["4"]},
    )
    task = project_question(row, CTX)
    assert task.context[0] == ("A", ("1", "", "3"))
    for data in [
        dict(row, original_id=False),
        dict(row, original_id=302),
        dict(row, revision="new"),
        dict(row, stage="iterative"),
        dict(row, answer="hidden"),
        dict(row, evidence=[]),
        dict(row, context={"A": [{"answer": "leak"}], "B": ["x"]}),
        dict(row, overlap=True),
        dict(row, knowledge_candidates=["secret"]),
        dict(row, document="target"),
    ]:
        with pytest.raises(ValueError):
            project_question(data, CTX)
    with pytest.raises(ValueError):
        project_question(dict(row, track=DERIVED), POOL)
    real = project_question(
        dict(row, original_id=1007, split="test"), replace(CTX, split="test")
    )
    assert real.original_id == 1007
    view = fixture(CTX)
    with pytest.raises(ValueError):
        view.question(False)
    with pytest.raises(ValueError):
        replace(view, questions=(task, task))
    with pytest.raises(ValueError):
        replace(fixture(POOL), questions=(task,))
    assert not unavailable(view, CONTEXT)
    assert all(unavailable(view, m) for m in REGISTRY)
    assert not view.documents
    with pytest.raises(ValueError):
        context_for(fixture(POOL), 0)


def test_shared_pool_rejects_target_hints_and_private_labels():
    from codal_rag.benchmark.external.registry import FB as release

    entry = dict(
        benchmark=release.name,
        revision=release.revision,
        track=FB.track,
        corpus=FB.corpus,
        split=FB.split,
        original_id="q",
        question="Sales?",
    )
    assert project_question(entry, FB).context == ()
    for k in (
        "doc_name",
        "document_id",
        "evidence",
        "answer",
        "financial_year",
        "company",
        "knowledge",
    ):
        with pytest.raises(ValueError, match="private"):
            project_question(dict(entry, **{k: "secret"}), FB)
    with pytest.raises(ValueError):
        project_question(dict(entry, corpus="notebook84"), FB)


def test_no_local_rehash_or_private_manifest_trust(tmp_path):
    save_json(
        [{"question": "forged"}], tmp_path / SUPPLIED / "validation" / "questions.json"
    )
    save_json({"manifest_hash": "forged"}, tmp_path / "private" / "manifest.json")
    with pytest.raises(ValueError, match="accepted release"):
        open_release(tmp_path, CTX)


def test_existing_codal_snapshot_projection_and_validation():
    doc, q = sample()
    q["reference_answer"] = "PRIVATE_REFERENCE"
    doc["metadata"]["private_label"] = "PRIVATE_REFERENCE"
    doc["blocks"][1]["gold_evidence"] = "PRIVATE_REFERENCE"
    data = snapshot([doc], [q], "fixture", "version")
    view = codal_snapshot(data, "development")
    assert view.selection == Selection(CODAL, THESIS, "development")
    assert "PRIVATE_REFERENCE" not in repr(view)
    assert view.question("q").text == q["question_text"]
    data["questions"][0]["reference_answer"] = "changed"
    with pytest.raises(ValueError, match="hash"):
        codal_snapshot(data, "development")


def test_mixed_namespace_and_no_manufactured_structure(tmp_path):
    a = fixture(FB)
    b = fixture(replace(FB, corpus="notebook84"))
    assert (
        a.documents[0]["blocks"][0]["block_id"]
        != b.documents[0]["blocks"][0]["block_id"]
    )
    with pytest.raises(ValueError):
        replace(a, documents=b.documents)
    with pytest.raises(ValueError):
        Corpus([a.documents[0], b.documents[1]], settings(), tmp_path)
    for doc in fixture(POOL).documents:
        assert doc["metadata"]["financial_period"] is None
        assert doc["blocks"][0]["page_number"] is None
        assert doc["blocks"][0]["heading_path"] == []
    methods = readiness(fixture(POOL))["methods"]
    assert {k for k, v in methods.items() if not v} == {"B1", "B2", "B3", "B5"}


def test_complete_markdown_pool_is_accepted_without_pdf_or_permission():
    source = dict(
        metadata=dict(
            document_id="report",
            document_version="rev",
            company="Alpha",
            financial_year="2021",
            financial_period="FY",
        ),
        pdf_sha256="a" * 64,
        markdown="Sales rose.",
    )
    view = replace(fixture(FB), members=(("report", "a" * 64),), documents=())
    doc = with_markdown(view, [source])
    assert doc.documents[0]["blocks"][0]["page_number"] is None
    assert (
        unavailable(doc, "P2") and unavailable(doc, "A1") and not unavailable(doc, "B2")
    )
    assert not readiness(doc)["real_execution"]
    for bad in (
        [],
        [dict(source, pdf_sha256="b" * 64)],
        [dict(source, gold="label")],
        [source, source],
    ):
        with pytest.raises(ValueError):
            with_markdown(view, bad)
    with pytest.raises(ValueError):
        markdown_document(
            FB, "pin", dict(source["metadata"], gold="hidden"), "Public text"
        )


def test_comparison_scope_and_locked_supplement():
    docs = fixture(FB).documents
    scope, _ = egar_scope("Compare NEX and ORB in 2023.", docs)
    assert set(scope.document_ids) == {"NEX-2023", "ORB-2023"}
    assert egar_scope("MTR in 2023", docs, locked=scope)[0] is None
    assert egar_scope("NEX in 2022", docs, locked=scope)[0] is None
    scope, _ = egar_scope("Compare Nexa sales in 2023 and 2022.", docs)
    assert set(scope.document_ids) == {"NEX-2022", "NEX-2023"}


def test_currency_and_scale_cannot_cross_currencies():
    assert number("($1,250.50)") == Decimal("-1250.50")
    assert numeric_tokens("($1.20 million)") == [Decimal("-1.20")]
    assert quantities("USD (1,200) thousand") == {(Decimal(-1200000), "usd")}
    assert quantities("(3.20%)") == {(Decimal("-3.20"), "percent")}
    assert quantities("€4 billion") == {(Decimal(4 * 10**9), "eur")}
    assert quantities("£1.2 million") == {(Decimal(1200000), "gbp")}
    assert quantities("($2) million") != {(Decimal(-2000000), "usd")}
    ev = {
        k: SimpleNamespace(text=t, year=k, heading_path=[])
        for k, t in (
            ("2023", "Revenue USD 12 million"),
            ("2022", "Revenue USD 10 million"),
        )
    }
    operands = [
        dict(evidence_id=k, quote=v.text, unit="USD million", period=k, value=n)
        for (k, v), n in zip(ev.items(), ["12", "10"])
    ]
    calc = dict(
        operation="percentage_change", operands=operands, result="20", result_unit="%"
    )
    assert validate_calculation(calc, ev)["valid"]
    with pytest.raises(ValueError, match="Conflicting currency"):
        validate_calculation(
            dict(calc, operands=[dict(operands[0], value="€12"), operands[1]]), ev
        )
    with pytest.raises(ValueError, match="Conflicting currency"):
        validate_calculation(dict(calc, result="$20"), ev)
    with pytest.raises(ValueError):
        validate_calculation(dict(calc, operands=operands[::-1]), ev)
    with pytest.raises(ValueError):
        validate_calculation(
            dict(
                calc,
                operation="identity",
                operands=operands[:1],
                result_unit="EUR million",
                result=12,
            ),
            ev,
        )
    ev["2022"].text = "Revenue EUR 10 million"
    operands[1].update(unit="EUR million", quote=ev["2022"].text)
    with pytest.raises(ValueError, match="unit mismatch"):
        validate_calculation(calc, ev)


def test_direct_index_rejects_unsupported_methods_and_real_sources(tmp_path):
    fixture_docs = fixture(POOL).documents
    corpus = Corpus(fixture_docs, settings(), tmp_path)
    with pytest.raises(ValueError, match="offline doubles"):
        corpus.prepare(REGISTRY["B3"])
    for name in ("B4", "B6", "A1", "E3"):
        with pytest.raises(ValueError, match="unavailable"):
            corpus.prepare(REGISTRY[name])
    public_docs = [
        dict(d, metadata=dict(d["metadata"], dataset_revision=FL.revision))
        for d in fixture_docs
    ]
    with pytest.raises(ValueError, match="synthetic"):
        Corpus(public_docs, settings(), tmp_path)
    with pytest.raises(ValueError, match="synthetic"):
        Corpus(
            fixture_docs,
            replace(settings(), smoke=False, embedding="intfloat/multilingual-e5-base"),
            tmp_path,
        )
