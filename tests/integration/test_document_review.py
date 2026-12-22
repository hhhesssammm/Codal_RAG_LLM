"""Temporary fictional review packets. No actual human reviews in this suite."""

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import shutil
import sys

import pytest

from codal_rag.benchmark.external import annotations as ann
from codal_rag.benchmark.external.review import observe
from codal_rag.documents.ingestion import Archive
from codal_rag.storage.json_io import digest, load_json, save_json

APP = Path(__file__).parents[2] / "apps" / "streamlit_app.py"


@pytest.fixture
def book(tmp_path, monkeypatch):
    root = tmp_path / "review"
    pages = []
    preview = b"synthetic"
    design = []
    for i in range(1, 61):
        job = dict(
            document_id="Sample",
            source_hash=digest(i),
            page_number=i,
            stratum="text",
            group="development" if i <= 12 else "heldout",
        )
        design.append(job)
        records = {}
        for name in ann.PROFILES:
            m = dict(
                benchmark="financebench",
                dataset_revision="pin",
                corpus="metadata360",
                document_id="Sample",
                document_version="rev",
                source_hash=digest(i),
                language="en",
                page_count=60,
                converter=name,
                converter_version="1",
                conversion_revision="revision",
                document_type="10q",
                financial_period=None,
            )
            records[name] = dict(
                status="converted",
                document=Archive.external(m, [(i, "# Line\n\nData")]),
            )
        if i == 60:
            records["docling"] = dict(status="failed", reason="synthetic failure")
        outputs = {k: observe(v, "Data") for k, v in records.items()}
        save_json(records, root / f"{i:02}.json")
        (root / f"{i:02}.png").write_bytes(preview)
        pages.append(
            dict(
                job,
                slot=i,
                records_hash=digest(records),
                preview_hash=sha256(preview).hexdigest(),
                outputs=outputs,
            )
        )
    packet = dict(version=ann.VERSION, design=design, pages=pages)
    save_json(packet, root / "review.json")
    monkeypatch.setattr(ann, "partition", lambda rows: rows)
    return ann.Review(root, digest(packet))


def labels(page):
    return dict(ann.template(page), text="# Line\n\nData", headings={"Line": 1})


def test_review_integrity_and_gold_rejection(book):
    assert book.report()["measurements"] is None
    with pytest.raises(ValueError):
        ann.Review(book.root, "untrusted")
    with pytest.raises(ValueError):
        ann.parse('{"one":1,"one":2}')
    with pytest.raises(ValueError):
        ann.parse('{"cost":NaN}')
    page, records, _ = book.read(1)
    target = labels(page)
    for wrong in [
        dict(target, answer="hidden"),
        dict(target, headings={"Title": True}),
        dict(target, cells={"x": {"value": "100"}}),
        dict(target, outputs={}),
        dict(target, text=" "),
    ]:
        with pytest.raises(ValueError):
            book.append(1, [], "author", "submitted", wrong, [], "")
    with pytest.raises(ValueError):
        ann.validate_labels(target, dict(page, stratum="table"), True)
    with pytest.raises(ValueError):
        book.append(1, [], "author", "reviewed", target, [], "no submission")
    with pytest.raises(ValueError):
        book.append(1, [], "author", "draft", target, ["unknown"], "")
    # Fail even for internally re-hashed files with a foreign namespace or answer field.
    geometry = records["geometry"]
    for change in ("private", "corpus"):
        if change == "private":
            geometry["gold_answer"] = "never project"
        else:
            del geometry["gold_answer"]
            geometry["document"]["metadata"]["corpus"] = "notebook84"
            page["outputs"]["geometry"]["conversion_hash"] = digest(
                geometry["document"]
            )
        save_json(records, book.root / "01.json")
        page["records_hash"] = digest(records)
        with pytest.raises(ValueError):
            book.read(1)
    (book.root / "02.png").write_bytes(b"other")
    with pytest.raises(ValueError):
        book.report()


def test_versioned_disagreement_and_no_overwrite(book, tmp_path):
    copy = ann.Review(shutil.copytree(book.root, tmp_path / "copy"), book.hash)
    target = labels(book.pages[0])

    def add(actor, status, notes=""):
        return book.append(1, book.history(1), actor, status, target, ["scale"], notes)

    add("A", "draft")
    with pytest.raises(ValueError, match="Concurrent"):
        book.append(1, [], "A", "submitted", target, [], "")
    add("A", "submitted")
    with pytest.raises(ValueError, match="differ"):
        add(" a ", "reviewed", "self")
    with pytest.raises(ValueError, match="rationale"):
        add("B", "reviewed")
    add("B", "disputed", "check scale")
    with pytest.raises(ValueError, match="Author"):
        add("B", "submitted")
    add("A", "submitted", "rechecked")
    add("B", "reviewed", "agreed")
    with pytest.raises(ValueError, match="closed"):
        add("A", "draft")
    path = book.root / "exports" / book.export(1)
    data = load_json(path)
    with pytest.raises(ValueError):
        copy.restore(2, data)
    modified = deepcopy(data)
    modified["events"][-1]["labels"]["text"] = "modified"
    with pytest.raises(ValueError):
        copy.restore(1, modified)
    assert not copy.history(1)
    copy.restore(1, data)
    copy.restore(1, data)
    assert copy.history(1) == book.history(1)
    assert copy.export(1) == path.name
    assert copy.report()["states"] == {"reviewed": 1, "pending": 59}


def test_paired_metrics_only_when_review_complete(book):
    for i, page in enumerate(book.pages, 1):
        ref = labels(page)
        submitted = book.append(i, [], "fiction A", "submitted", ref, [], "")
        book.append(i, [submitted], "fiction B", "reviewed", ref, [], "test")
    report = book.report()
    assert not report["scientific_approval"]
    metrics = report["measurements"]
    assert metrics["heldout"]["docling"]["missing"] == 1
    assert metrics["development"]["geometry"]["pages"] == 12
    assert metrics["all"]["docling"]["metrics"]["page_failure_rate"]["value"] == 1 / 60
    assert metrics["all"]["geometry"]["metrics"]["scale"]["value"] is None


def run_app(book, monkeypatch, address="127.0.0.1"):
    import streamlit as st
    from streamlit.testing.v1 import AppTest

    original = st.get_option
    monkeypatch.setattr(
        st, "get_option", lambda k: address if k == "server.address" else original(k)
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [str(APP), "--review-dir", str(book.root), "--packet-hash", book.hash],
    )
    return AppTest.from_file(str(APP)).run()


def test_private_streamlit_mode_and_history(book, monkeypatch):
    app = run_app(book, monkeypatch)
    assert not app.exception and not app.error
    assert "ci_navigation" not in app.session_state
    assert not app.get("download_button") and not app.get("file_uploader")
    app.radio(key="qr_view").set_value("ساختار و موقعیت").run()
    assert (
        not app.exception and app.selectbox(key="qr_inspect_engine").value == "geometry"
    )
    app.radio(key="qr_view").set_value("ثبت ارزیابی").run()
    app.button[1].click().run()
    assert app.error and not book.history(1)
    app.text_input(key="qr_reviewer").set_value("synthetic")
    app.text_area[0].set_value("private review text")
    app.button[0].click().run()
    assert not app.exception and book.history(1)[0]["status"] == "draft"
    app.selectbox(key="qr_slot").set_value(2).run()
    assert app.text_area[0].value == ""
    app.selectbox(key="qr_slot").set_value(1).run()
    app.radio(key="qr_view").set_value("نسخه‌ها").run()
    app.button[0].click().run()
    assert not app.exception and list((book.root / "exports").glob("*.json"))


def test_private_review_is_not_remote_or_query_controlled(book, monkeypatch, tmp_path):
    from streamlit.testing.v1 import AppTest

    blocked = run_app(book, monkeypatch, "0.0.0.0")
    assert blocked.error and not blocked.exception and not blocked.radio
    monkeypatch.setenv("CODAL_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setattr(sys, "argv", [str(APP)])
    normal = AppTest.from_file(str(APP))
    normal.query_params["review-dir"] = str(book.root)
    normal.query_params["packet-hash"] = book.hash
    normal.run()
    assert not normal.exception and normal.radio(key="ci_navigation")
    assert "qr_reviewer" not in normal.session_state
