from hashlib import sha256
import pytest
from codal_rag.benchmark.external.conversion import convert_page, correct_page
from codal_rag.benchmark.external.sampling import select, probes
from codal_rag.benchmark.external.sources import (
    supplied,
    derived,
    attribution_links,
    FL,
    Track,
)
from codal_rag.documents.ingestion import Archive, FIELDS, Markdown
from codal_rag.documents.canonical import span, resolve, matching_view
from codal_rag.storage.json_io import digest, load_json, save_json

MARKDOWN = "# Balance sheet\n\n## Assets\n\n(in $ millions)\n\n| Item | FY 2022 | FY 2023 |\n|---|---|---|\n|EPS|($2.40)|5.0%|\n\n(1) Per share."
RAW = b"synthetic pdf"
META = dict(
    document_id="report",
    document_version="rev",
    source_hash=sha256(RAW).hexdigest(),
    page_count=3,
    language="en",
    converter="fake",
    converter_version="1",
    conversion_revision="c",
    benchmark="financebench",
    dataset_revision="pin",
    corpus="notebook84",
    document_type="10q",
    financial_period=None,
)
PROFILE = dict(converter="fake", converter_version="1", settings={})


def test_external_contract_does_not_change_archive(tmp_path):
    with pytest.raises(ValueError):
        Archive(tmp_path).register(RAW, META, Markdown())
    assert "notice_id" in FIELDS
    d = Archive.external(META, [(1, MARKDOWN), (2, MARKDOWN)])
    assert d["metadata"]["financial_period"] is None
    t, u = [b for b in d["blocks"] if b["kind"] == "table"]
    assert t["heading_path"] == ["Balance sheet", "Assets"]
    assert u["possible_continuation_of"] == t["block_id"]
    assert t["columns"][1]["header"] == "FY 2022"
    assert span(d, t, row_id="r2", column_id="c1")["text"] == "($2.40)"
    assert resolve(d, span(d, t)) == t
    assert (
        u["block_id"]
        == Archive.external(META, [(2, MARKDOWN)])["blocks"][3]["block_id"]
    )
    assert d == Archive.external(META, [(1, MARKDOWN), (2, MARKDOWN)])
    assert (
        Archive.external(
            dict(META, document_type="8k", document_version="new"), [(1, MARKDOWN)]
        )["blocks"][3]["block_id"]
        != t["block_id"]
    )
    assert matching_view("($5)\t  2.5%")[0] == "($5) 2.5%"


class Fake:
    name = "fake"

    def __init__(self):
        self.calls = 0

    def convert_page(self, source, page, settings):
        self.calls += 1
        if self.calls == 1:
            raise OSError("conversion interrupted")
        return MARKDOWN


def test_recovery_namespaces_integrity_and_corrections(tmp_path):
    a = Fake()

    def run(m=META, p=PROFILE):
        return convert_page(tmp_path, m, RAW, 1, a, p)

    assert run()["status"] == "failed"
    first = run()
    assert first["status"] == "converted"
    second = run(dict(META, corpus="metadata360"))
    assert a.calls == 2 and second["resumed"]
    doc = first["document"]
    assert second["document"]["metadata"]["corpus"] == "metadata360"
    assert doc["metadata"]["corpus"] == "notebook84"
    assert second["document"]["blocks"] == doc["blocks"]
    assert not run(p=dict(PROFILE, settings={"x": 1}))["resumed"]
    assert not run(p=dict(PROFILE, converter_version="2"))["resumed"]
    assert a.calls == 4
    with pytest.raises(ValueError):
        run(dict(META, source_hash="changed"))
    kw = dict(
        prior_hash=digest(doc), reviewer="Reviewer", reason="Fix header", revision="r1"
    )
    changed = correct_page(tmp_path, doc, MARKDOWN + " corrected", **kw)
    assert changed["metadata"]["corrections"][0]["previous"] == digest(doc)
    assert run()["document"] == doc
    with pytest.raises(ValueError):
        correct_page(tmp_path, changed, "wrong", **kw)
    obj = tmp_path / "objects" / (first["receipt"]["object"] + ".json")
    save_json(dict(load_json(obj), markdown="tampered"), obj)
    with pytest.raises(ValueError):
        run()


def test_supplied_and_derived_provenance():
    task = dict(
        benchmark=FL.name,
        revision=FL.revision,
        track=Track.SUPPLIED.value,
        split="validation",
        original_id=4,
        context={"Z": ["x", "", "y"], "A": ["z"]},
        hidden="secret",
    )
    public = supplied(task, "validation")
    assert [c["ticker"] for c in public["companies"]] == ["Z", "A"]
    b = public["companies"][0]["blocks"]
    assert (
        b[1]["blank"] and b[2]["paragraph_index"] == 2 and b[1]["page_number"] is None
    )
    assert "secret" not in str(public)
    raw = {
        "key": {"original_id": 4},
        "clauses": [{"cid": 0, "evidence": {"Z": [1, 2, 4], "A": None}}],
    }
    links = attribution_links(raw, public)["clauses"][0]
    assert [l["status"] for l in links["refs"]] == [
        "blank",
        "addressable",
        "invalid",
        "invalid",
    ]
    assert links["original"] == raw["clauses"][0]["evidence"]
    with pytest.raises(ValueError):
        supplied(dict(task, context={"A": ["x"], "Z": [None]}), "validation")
    pid = digest([Track.DERIVED.value, FL.revision, "validation", "Z", "x"])
    passage = derived(
        dict(ticker="Z", passage_id=pid, text="x", original_id=4), "validation"
    )
    assert passage["block"]["block_id"] != b[0]["block_id"]
    assert "original_id" not in str(passage) and "paragraph_index" not in str(passage)


def test_answer_blind_selector():
    rows = [dict(source_hash=str(i), page_number=1, stratum="text") for i in range(75)]
    assert len(select(rows)) == 60 and select(rows) == select(rows[::-1])
    assert probes("x", 1) == [1]
    with pytest.raises(ValueError):
        select(rows[:50])


def test_position_joins_and_numeric_guards():
    from codal_rag.documents.locations import page_number, locate

    doc = Archive.external(
        META,
        [
            (1, MARKDOWN + "\n\nOperating income\n\nfell 5.2%.\n\nNote\n\nNote"),
            (3, "More"),
        ],
    )
    assert page_number(0, 3) == 1
    assert locate(doc, 0, "Operating income")["status"] == "exact"
    assert locate(doc, 0, "Note")["status"] == "ambiguous"
    assert locate(doc, 1, "More")["status"] == "unresolved"
    assert locate(doc, -1, "More")["status"] == "unresolved"
    assert locate(doc, 0, "5.0")["status"] == "page_only"
    assert locate(doc, 0, "$2.40")["status"] == "page_only"
    combined = locate(doc, 0, "Operating   income fell 5.2%.")
    assert combined["status"] == "verified_structural" and len(combined["spans"]) == 2
    table = locate(doc, 0, "EPS ($2.40) 5.0%")
    assert [s["column_id"] for s in table["spans"]] == ["c0", "c1", "c2"]
    assert table["spans"][1]["row_id"] == "r2"
    assert locate(doc, 0, "($2.40)")["spans"] == table["spans"][1:2]
    for s in combined["spans"] + table["spans"]:
        assert resolve(doc, s)["page_number"] == 1
    line = "A long sentence with completely reliable coordinates."
    part = locate(Archive.external(META, [(1, line)]), 0, line + "\nmissing evidence")
    assert (
        part["status"] == "partial"
        and part["spans"] == []
        and len(part["candidates"]) == 1
    )


def test_synthetic_paired_metrics_and_unreviewed_rejection():
    from codal_rag.documents.audit import external_audit, CONVERTERS
    from codal_rag.benchmark.external.review import observe

    cell = dict(
        value="(5)",
        row="r2",
        column="c1",
        negative=True,
        unit="USD",
        period="FY 2022",
        source_location="source:row:column",
    )
    reference = []
    observations = {k: [] for k in CONVERTERS}
    pages = []
    for i in range(60):
        ident = dict(source_hash="fixture", page_number=i + 1, stratum="complex")
        target = dict(
            ident,
            text="abc",
            headings={"Sales": 2},
            cells={"id": cell},
            source_location=f"p{i}",
        )
        reference.append(target)
        outputs = {}
        for name in CONVERTERS:
            if i == 0 and name == "docling":
                outputs[name] = {"status": "failed"}
                continue
            outputs[name] = dict(
                status="converted", conversion_hash="fake", text_hash=digest("abc")
            )
            observations[name].append(dict(target, conversion_hash="fake", errors=[]))
        pages.append(dict(ident, outputs=outputs))
    packet = dict(version="financebench-paired/1", synthetic=True, pages=pages)
    note = dict(
        packet_hash=digest(packet),
        annotator="fixture",
        reviewer="test",
        annotation_version="v1",
        reviewed_at="test",
        human_reviewed=True,
        reference=reference,
        observations=observations,
    )
    with pytest.raises(ValueError, match="synthetic"):
        external_audit(packet, note, expected_hash=digest(packet))
    # Exercise the validation branch in memory only. No scientific measurements are saved.
    packet["synthetic"] = False
    note["packet_hash"] = digest(packet)
    with pytest.raises(ValueError):
        external_audit(
            packet, dict(note, human_reviewed=False), expected_hash=digest(packet)
        )
    result = external_audit(packet, note, expected_hash=digest(packet))
    assert result["approval"] == "pending"
    assert (
        result["scores"]["docling"]["metrics"]["page_failure_rate"]["value"] == 1 / 60
    )
    metrics = result["scores"]["pymupdf4llm"]["metrics"]
    for field in (
        "heading_f1",
        "heading_level_accuracy",
        "value",
        "row",
        "column",
        "negative",
        "period",
        "unit",
        "alignment",
        "source_location",
    ):
        assert metrics[field] == dict(n=120 if field == "heading_f1" else 60, value=1)
    assert metrics["cer"]["value"] == 0
    observations["docling"][0]["text"] = "edited converter"
    with pytest.raises(ValueError, match="Observation"):
        external_audit(packet, note, expected_hash=digest(packet))
    assert (
        observe(dict(status="failed", reason="error"), "($235)")["numbers_found"] == 0
    )


def test_repeated_headers_and_unrecoverable_structures():
    text = MARKDOWN + "\n\n<table><tr><td rowspan='2'>USD</td></tr></table>"
    doc = Archive.external(META, [(1, text), (3, "Text after a gap")])
    assert not doc["blocks"][-1]["heading_path"]
    assert any(
        "html_or_merged_table_requires_review" in b["review_flags"]
        for b in doc["blocks"]
    )
    table = next(b for b in doc["blocks"] if b["kind"] == "table")
    assert {"($2.40)", "FY 2022", "FY 2023", "%"} <= {
        x["text"] for x in table["financial_cues"]
    }
    for c in table["financial_cues"]:
        assert table["text"][c["start"] : c["end"]] == c["text"]
    assert any("possible_footnote" in b["review_flags"] for b in doc["blocks"])


def test_checkpoint_self_hash_and_wrong_source_page(tmp_path):
    a = Fake()
    a.calls = 1
    r = convert_page(tmp_path, META, RAW, 1, a, PROFILE)
    ck = tmp_path / META["source_hash"] / (digest(r["receipt"]["identity"]) + ".json")
    save_json(dict(load_json(ck), object="1" * 64), ck)
    with pytest.raises(ValueError, match="checkpoint"):
        convert_page(tmp_path, META, RAW, 1, a, PROFILE)
    with pytest.raises(ValueError, match="page"):
        convert_page(tmp_path, META, RAW, 0, a, PROFILE)


def test_preserve_spaced_signs_and_scales():
    from codal_rag.documents.locations import locate

    doc = Archive.external(META, [(1, "( $ 120 ) and 43 million at 2.5 %")])
    for q in ("120", "43", "2.5", "2", "5"):
        assert not locate(doc, 0, q)["spans"]
    assert locate(doc, 0, "43 million")["status"] == "exact"
    assert locate(doc, 0, "2.5 %")["status"] == "exact"


def test_explicit_merged_cell_coordinates():
    from codal_rag.documents.locations import locate

    raw = (
        '<table><tr><th rowspan="2">EPS</th><th colspan="2">FY 2023</th></tr>\n'
        "<tr><td>($0.12)</td><td>0.60</td></tr></table>"
    )
    doc = Archive.external(META, [(1, raw)])
    b = doc["blocks"][0]
    assert b["rows"][0]["cells"][1]["column_span"] == 2
    assert b["rows"][0]["cells"][0]["row_span"] == 2
    assert locate(doc, 0, "($0.12)")["spans"] == [
        span(doc, b, row_id="r1", column_id="c1")
    ]
    assert len(b["columns"]) == 3


def test_layout_order_is_only_used_for_unique_roundtrips():
    from codal_rag.documents.locations import locate

    doc = Archive.external(META, [(1, "Net sales\n\nNet loss\n\n$10\n\n($3)")])
    for b, (x, y) in zip(doc["blocks"], [(1, 10), (1, 20), (70, 10), (70, 20)]):
        b["bbox"] = [x, y, x + 12, y + 5]
    hit = locate(doc, 0, "Net sales $10")
    assert hit["order"] == "row_order" and hit["status"] == "verified_structural"
    assert [s["text"] for s in hit["spans"]] == ["Net sales", "$10"]
    assert locate(doc, 0, "Net loss $3")["status"] == "page_only"
