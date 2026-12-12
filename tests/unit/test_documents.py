import pytest
from codal_rag.documents.ingestion import Archive, Markdown, FIELDS
from codal_rag.documents.canonical import span, resolve, build
from codal_rag.documents.audit import audit

META = {
    **dict.fromkeys(FIELDS, "synthetic"),
    "company_id": "co",
    "financial_year": "1403",
    "document_id": "d",
    "document_version": "1",
    "source_hash": "fixture",
    "source_url": "https://example.invalid",
    "split": "development",
}
TEXT = "# الف\n\n## ب\n\nمتن نمونه\n\n| عنوان | عدد |\n| --- | --- |\n| تست | (۲) |"


def test_canonical(tmp_path):
    a = Archive(tmp_path)
    doc = a.register(TEXT.encode("utf-8"), META, Markdown())
    t = doc["blocks"][-1]
    s = span(doc, t, row_id="r2", column_id="c1")
    assert s["text"] == "(۲)" and s["page_number"] is None
    assert resolve(doc, s)["heading_path"] == ["الف", "ب"]
    assert span(doc, t, row_id="r2", column_id="c1") == s
    with pytest.raises(ValueError):
        resolve(doc, {**s, "start": 1})
    assert a.original(doc["metadata"]["source_hash"]) == TEXT.encode("utf-8")
    with pytest.raises(ValueError):
        a.register(TEXT.encode("utf-8"), META, Markdown())
    newer = dict(META, document_version="2", notice_id="new")
    a.register((TEXT + "\n").encode("utf-8"), newer, Markdown(), supersedes="1")
    assert [d["metadata"]["document_version"] for d in a.current()] == ["2"]
    with pytest.raises(ValueError):
        build(META, [(1, "")])


def test_conversion():
    page = dict(
        source_hash="fixture",
        page_number=1,
        stratum="table",
        text="abc",
        headings={"a": 1},
        cells={"i": dict(value="x", negative=True, row=1, column=2)},
    )
    result = audit([page], [dict(page, text="ab", headings={"a": 2})])
    assert (
        result["metrics"]["cer"]["value"] == 1 / 3
        and result["metrics"]["alignment"]["value"] == 1
    )
    assert result["metrics"]["heading_level_accuracy"]["value"] == 0
    assert audit([page], [])["missing"] == 1


def test_page_metadata(monkeypatch):
    from types import SimpleNamespace
    import sys
    from codal_rag.documents.ingestion import PyMuPDF4LLM

    monkeypatch.setitem(
        sys.modules,
        "pymupdf4llm",
        SimpleNamespace(
            to_markdown=lambda *a, **kw: [
                dict(metadata=meta, text="fixture")
                for meta in ({"page_number": 3}, {"page": 4}, {})
            ]
        ),
    )
    assert [n for n, _ in PyMuPDF4LLM().convert("fixture.pdf")] == [3, 4, None]
