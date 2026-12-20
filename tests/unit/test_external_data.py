"""No upstream records, PDFs, inference APIs or code execution."""

from dataclasses import replace
from hashlib import sha256
from io import BytesIO
import json
from random import Random

import pytest

from codal_rag.benchmark import schema
from codal_rag.benchmark.external import acquisition as files
from codal_rag.benchmark.external.adapters import catalog, financebench, finlfqa
from codal_rag.benchmark.external.alignment import align, Prediction
from codal_rag.benchmark.external.overlap import audit_overlap
from codal_rag.benchmark.external.registry import (
    FB,
    FL,
    LIMITS,
    REGISTRY,
    VERSION,
    Corpus,
    Issue,
    Track,
    MappingStatus,
    applicable,
)
from codal_rag.benchmark.external.runtime import project, passage_pool, PublicScope
from codal_rag.benchmark.external.snapshot import summary


def make_fin(i=302, **kw):
    c = dict(
        cid=0,
        clause="PRIVATE conclusion",
        code="raise AssertionError('PRIVATE')",
        code_execution_result="PRIVATE",
        inference=[],
        evidence={"BB": [2], "AA": [0]},
        **{"professional knowledge": "synthetic formula"},
    )
    row = {
        "id": i,
        "question": "Q",
        "answer": "PRIVATE answer",
        "topic": "PRIVATE class",
        "context": json.dumps(
            {"BB": ["paragraph", "", f"last {i}"], "AA": ["evidence"]}
        ),
        "professional knowledge list": ["synthetic formula", "another formula"],
        "clauses": json.dumps([c]),
        "numerical_values": [9.99],
        "extra": "PRIVATE extra",
    }
    row.update(kw)
    return row


def make_fb():
    return dict(
        financebench_id="q1",
        company="PRIVATE",
        question_type="PRIVATE category",
        doc_name="secret",
        question="Q",
        answer="PRIVATE answer",
        dataset_subset_label="OPEN_SOURCE",
        evidence=[
            dict(
                doc_name="secret",
                evidence_page_num=0,
                evidence_text="PRIVATE",
                evidence_text_full_page="PRIVATE text",
            )
        ],
    )


def docs(*years, available=True):
    return catalog(
        [dict(doc_name="secret", company="PRIVATE", doc_period=y) for y in years],
        {"secret": dict(sha256="f" * 64, pages=2)},
        {"secret"} if available else set(),
    )


def test_registry_rights_and_source_pins():
    assert VERSION == "external-data/1.0"
    assert REGISTRY[FB.name].license == "CC BY-NC 4.0" and FL.license == "MIT"
    for r in (FB, FL):
        assert r.attribution and r.annotations and r.language == "en"
        assert r.code_rights and r.filing_rights
        assert len(r.git_revision) == len(r.revision) == 40
    assert not LIMITS["scoring_enabled"] and not LIMITS["code_execution_enabled"]
    assert "Phase 4" in LIMITS["planned_correction"]
    assert set(files.SOURCES) == {
        "questions",
        "metadata",
        "merged",
        "validation",
        "test",
    }
    for k, item in files.SOURCES.items():
        revision = (
            FB.git_revision
            if k in {"questions", "metadata"}
            else FB.revision
            if k == "merged"
            else FL.revision
        )
        assert f"/{revision}/" in item.url and len(item.sha256) == 64 and item.size > 0
    assert (
        files.SOURCES["test"].sha256
        == "ea0de3b1bfa2a75553c8c0bea38a9512038c65f3b41d3d6724a84e97883f2515"
    )


def test_corpus_membership():
    notebook = files.documents(Corpus.NOTEBOOK)
    paper = files.documents(Corpus.PAPER)
    assert (
        len(notebook) == 84 and len(paper) == 360 and notebook.items() < paper.items()
    )
    assert len({v.sha256 for v in paper.values()}) == 360
    assert all(
        f"/{FB.git_revision}/pdfs/" in a.url and a.size > 0 for a in paper.values()
    )
    assert files.documents(Corpus.NONE) == {}
    assert "FOOTLOCKER_2023_annualreport" in paper.keys() - notebook.keys()
    with pytest.raises(ValueError):
        files.documents("metadata360")


def test_atomic_verified_cache(tmp_path, monkeypatch):
    data = b"demo"
    a = files.Artifact(
        "https://example.invalid/pinned", sha256(data).hexdigest(), len(data)
    )
    calls = []

    def download(url, timeout):
        calls.append(url)
        return BytesIO(data)

    monkeypatch.setattr(files, "urlopen", download)
    p = files.fetch(a, tmp_path)
    assert p.read_bytes() == data
    assert files.fetch(a, tmp_path) == p and calls == [a.url]
    p.write_bytes(b"evil")
    with pytest.raises(ValueError, match="Checksum"):
        files.fetch(a, tmp_path)
    for bad in [b"bad!", b"incomplete transfer", b""]:
        monkeypatch.setattr(files, "urlopen", lambda *a, **k: BytesIO(bad))
        with pytest.raises(ValueError):
            files.fetch(a, tmp_path, repair=True)
        assert p.read_bytes() == b"evil" and list(p.parent.iterdir()) == [p]
    monkeypatch.setattr(files, "urlopen", download)
    assert files.fetch(a, tmp_path, repair=True).read_bytes() == data
    with pytest.raises(ValueError):
        replace(a, sha256="../escape").path(tmp_path)


def test_financebench_no_conflict_resolution_or_renumbering():
    row = make_fb()
    registry = docs(2023, 2022)
    d = registry["secret"]
    assert d.periods == (2022, 2023) and len(d.metadata_rows) == 2
    assert {Issue.CONFLICT, Issue.DUPLICATE} == set(d.flags)
    r = financebench([row], registry)[0]
    assert r.periods == d.periods and Issue.CONFLICT in r.integrity.flags
    assert r.pages_zero_based == (("secret", 0),)
    assert r.integrity.mapping is MappingStatus.PAGE
    assert not r.integrity.evidence_mappable and not r.integrity.fully_evaluable
    assert r.integrity.eligible_metrics == ("answer_text",)
    assert r.raw == row


def test_document_availability_does_not_replace_other_statuses():
    row = make_fb()
    no = financebench([row], docs(2023, available=False))[0]
    assert no.integrity.structurally_valid and no.integrity.imported
    assert not no.integrity.document_available
    assert no.integrity.mapping is MappingStatus.UNAVAILABLE
    assert Issue.DOCUMENT in no.integrity.flags
    assert "page_recall" not in applicable(no, Track.SHARED)
    complete = financebench([row], docs(2023))[0]
    assert "page_recall" in applicable(complete, Track.SHARED)
    assert complete.integrity.document_available
    assert applicable(complete, Track.ORACLE) == ()
    with pytest.raises(ValueError):
        applicable(complete, Track.SUPPLIED)


@pytest.mark.parametrize(
    "page,issue",
    [(2, Issue.RANGE), (-1, Issue.RANGE), (False, Issue.INVALID), ("0", Issue.INVALID)],
)
def test_bad_pages_preserved(page, issue):
    q = make_fb()
    q["evidence"][0]["evidence_page_num"] = page
    r = financebench([q], docs(2023))[0]
    assert issue in r.integrity.flags and not r.integrity.structurally_valid
    assert r.raw["evidence"][0]["evidence_page_num"] == page


def test_no_implicit_scope_or_reference_fields():
    r = financebench([make_fb()], docs(2023))[0]
    out = project(r, Track.SHARED, corpus=Corpus.PAPER)
    assert set(out) == {
        "benchmark",
        "revision",
        "split",
        "original_id",
        "question",
        "track",
        "corpus",
    }
    assert "PRIVATE" not in json.dumps(out) and "secret" not in json.dumps(out)
    grant = PublicScope(
        r.key,
        Corpus.PAPER,
        next(iter(files.documents(Corpus.PAPER))),
        "explicit_user_input",
    )
    assert (
        project(r, Track.RESTRICTED, corpus=Corpus.PAPER, scope=grant)["document"]
        == grant.document
    )
    for invalid in [
        None,
        replace(grant, task=replace(r.key, original_id="q2")),
        replace(grant, corpus=Corpus.NOTEBOOK),
        replace(grant, document="secret"),
        replace(grant, authority="gold"),
    ]:
        with pytest.raises(ValueError):
            project(r, Track.RESTRICTED, corpus=Corpus.PAPER, scope=invalid)
    with pytest.raises(ValueError):
        project(r, Track.SHARED, corpus=Corpus.PAPER, scope=grant)
    with pytest.raises(ValueError):
        project(r, Track.SHARED)


@pytest.mark.parametrize(
    "track", [Track.ORACLE, Track.FULL, Track.SHARED, Track.RESTRICTED]
)
def test_unavailable_or_wrong_track_fails_closed(track):
    r = finlfqa([make_fin()], "test")[0]
    with pytest.raises(ValueError):
        project(r, track)


def test_finlfqa_private_and_track_specific_inputs():
    raw = make_fin()
    before = json.dumps(raw)
    r = finlfqa([raw], "test")[0]
    assert r.companies == ("BB", "AA") and not r.source_documents and not r.periods
    assert r.key.original_id == 302 and r.clauses[0]["code"].startswith("raise")
    assert r.integrity.evidence_mappable and r.integrity.supplied_context_available
    assert not r.integrity.document_available and not r.integrity.fully_evaluable
    assert Issue.BLANK in r.integrity.flags and r.integrity.structurally_valid
    assert "paragraph_attribution" in applicable(r, Track.SUPPLIED)
    assert "paragraph_attribution" not in applicable(r, Track.DERIVED)
    assert applicable(r, Track.FULL) == ()
    supplied = project(r, Track.SUPPLIED)
    assert list(supplied["context"]) == ["BB", "AA"]
    assert supplied["context"]["BB"] == ["paragraph", "", "last 302"]
    assert "knowledge_candidates" not in supplied
    for stage in ("attribution", "iterative"):
        extended = project(r, Track.SUPPLIED, stage=stage)
        assert extended["knowledge_candidates"] == raw["professional knowledge list"]
        assert "PRIVATE" not in json.dumps(extended)
    supplied["context"]["BB"].clear()
    assert r.context[0][1][2] == "last 302" and json.dumps(raw) == before
    plain = project(r, Track.DERIVED)
    assert set(plain) == {
        "benchmark",
        "revision",
        "split",
        "original_id",
        "question",
        "track",
    }
    with pytest.raises(ValueError):
        project(r, Track.DERIVED, stage="iterative")
    pool = passage_pool([r, r], "test")
    assert len(pool) == 3 and all(
        set(x) == {"ticker", "passage_id", "text"} for x in pool
    )
    assert "PRIVATE" not in json.dumps([pool, plain, supplied])
    with pytest.raises(ValueError):
        passage_pool([r], "validation")


@pytest.mark.parametrize(
    "v,expected",
    [
        ([3], Issue.RANGE),
        ([-1], Issue.RANGE),
        ([1], Issue.INVALID),
        ([True], Issue.INVALID),
        (None, Issue.NULL),
        ([None], Issue.NULL),
        ("1", Issue.INVALID),
        ([], Issue.EMPTY),
    ],
)
def test_unusable_attributions_retained(v, expected):
    raw = make_fin()
    clauses = json.loads(raw["clauses"])
    clauses[0]["evidence"] = {"BB": v, "AA": []}
    raw["clauses"] = json.dumps(clauses)
    r = finlfqa([raw], "test")[0]
    assert expected in r.integrity.flags and r.clauses[0]["evidence"]["BB"] == v
    assert not r.integrity.evidence_mappable
    assert "paragraph_attribution" not in r.integrity.eligible_metrics
    assert "answer_text" in r.integrity.eligible_metrics


def test_partial_missing_unsupported_and_duplicate_records():
    row = make_fin(numerical_values=[])
    clauses = json.loads(row["clauses"])
    clauses[0].update(inference=[99], code=123, evidence={"AA": [0], "BB": [55]})
    row["clauses"] = json.dumps(clauses)
    r = finlfqa([row], "test")[0]
    assert {Issue.INFERENCE, Issue.UNSUPPORTED, Issue.NUMBERS, Issue.RANGE} <= set(
        r.integrity.flags
    )
    assert r.integrity.mapping == MappingStatus.PARTIAL
    assert "numerical_values" not in r.integrity.eligible_metrics
    assert not finlfqa([make_fin(answer=None)], "test")[0].integrity.eligible_metrics
    assert (
        Issue.CONTEXT
        in finlfqa([make_fin(context="broken")], "test")[0].integrity.flags
    )
    duplicates = finlfqa([row, row], "test")
    assert len(duplicates) == 2 and summary(duplicates)["unique_ids"] == 1
    for duplicate in duplicates:
        assert Issue.DUPLICATE in duplicate.integrity.flags
        with pytest.raises(ValueError):
            project(duplicate, Track.SUPPLIED)
    assert all(
        Issue.DUPLICATE in x.integrity.flags
        for x in financebench([make_fb()] * 2, docs(2022))
    )


def test_overlap_is_private_and_retains_official_splits():
    a = make_fin(0, question="  Total  REVENUE ")
    b = make_fin(302, question="total revenue", context=a["context"])
    val = finlfqa([a], "validation")
    test = finlfqa([b], "test")
    report = audit_overlap(val, test)
    assert report["distinct_shared"] == dict(
        id=0, question=1, ticker=2, pairs=1, contexts=1, paragraph=3, ticker_paragraph=3
    )
    assert report["labels"][0]["original_id"] == 302
    assert "intersections" not in json.dumps(project(test[0], Track.SUPPLIED))
    with pytest.raises(ValueError):
        audit_overlap(test, val)
    assert schema.public(
        {"question_id": "abc", "question_text": "Q", "claims": [{}]}
    ) == {"question_id": "abc", "question_text": "Q"}
    with pytest.raises(ValueError, match="Invalid dataset"):
        schema.validate({"schema_version": VERSION})


@pytest.mark.parametrize(
    "split,ids", [("validation", range(302)), ("test", range(302, 1008))]
)
def test_exact_ids_shuffled_subsets_missing_and_original_order(split, ids):
    rows = finlfqa([make_fin(i) for i in ids], split)
    predictions = [Prediction(r.key, str(r.key.original_id)) for r in rows]
    Random(20).shuffle(predictions)
    pairs = align(rows, predictions, split=split)
    assert [p.reference.key.original_id for p in pairs] == list(ids)
    assert all(
        p.reference.context[0][1][2] == "last " + p.prediction.text for p in pairs
    )
    subset = [ids[-1], ids[0]]
    pairs = align(rows, [Prediction(rows[0].key, "A")], split=split, subset=subset)
    assert pairs[0].reference.key.original_id == ids[-1] and pairs[0].prediction is None
    assert pairs[1].prediction.text == "A"


def test_alignment_rejects_wrong_keys_and_duplicates():
    rows = finlfqa([make_fin(), make_fin(604)], "test")
    p = Prediction(rows[0].key, "A")
    for changes in (
        dict(original_id=303),
        dict(original_id=0),
        dict(split="validation"),
        dict(original_id=True),
        dict(original_id="302"),
        dict(revision="floating"),
        dict(benchmark="financebench"),
    ):
        with pytest.raises(ValueError):
            align(rows, [Prediction(replace(p.key, **changes), "B")], split="test")
    with pytest.raises(ValueError):
        align(rows, [p, p], split="test")
    with pytest.raises(ValueError):
        align(rows + rows, [], split="test")
    for subset in ([604], [604, 604], [2222]):
        with pytest.raises(ValueError):
            align(rows, [p], split="test", subset=subset)
    with pytest.raises(ValueError):
        align(rows, [p], split="validation")


def test_inventory_checksum_even_if_counts_are_unchanged(monkeypatch):
    entries = files.pins()
    entries[next(iter(entries))]["sha256"] = "0" * 64
    monkeypatch.setattr(files, "load_json", lambda p: entries)
    with pytest.raises(ValueError, match="checksum mismatch"):
        files.documents(Corpus.PAPER)


def test_gold_mutation_cannot_change_public_question_or_passage_pool():
    before = make_fin()
    after = dict(
        before,
        answer="alternate answer",
        topic="alternate topic",
        numerical_values=[72],
    )
    clauses = json.loads(after["clauses"])
    clauses[0].update(
        code="another private reference", evidence={"AA": [110], "BB": [None]}
    )
    after["clauses"] = json.dumps(clauses)
    a, b = [finlfqa([row], "test")[0] for row in (before, after)]
    assert a.integrity != b.integrity
    assert project(a, Track.SUPPLIED) == project(b, Track.SUPPLIED)
    assert project(a, Track.DERIVED) == project(b, Track.DERIVED)
    assert passage_pool([a], "test") == passage_pool([b], "test")
    fb = make_fb()
    changed = dict(
        fb, answer="other", company="another", doc_name="changed", evidence=[]
    )
    a, b = [financebench([row], docs(2023))[0] for row in (fb, changed)]
    assert project(a, Track.SHARED, corpus=Corpus.NOTEBOOK) == project(
        b, Track.SHARED, corpus=Corpus.NOTEBOOK
    )
