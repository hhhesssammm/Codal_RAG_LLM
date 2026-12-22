"""Synthetic pages only. No PDFs or conversion extras required."""

from copy import deepcopy
from hashlib import sha256

import pytest

from codal_rag.benchmark.external.conversion import convert_page
from codal_rag.benchmark.external.crosswalk import gap_reason, line_index, transfer
from codal_rag.benchmark.external.quality import claim_store, partition, private_path
from codal_rag.documents.audit import audit
from codal_rag.documents.canonical import resolve, span
from codal_rag.documents.geometry import Line, continuation, render
from codal_rag.storage.json_io import digest, load_json, save_json

RAW = b"fictional annual report"
META = dict(
    benchmark="financebench",
    dataset_revision="benchmark-v1",
    corpus="metadata360",
    document_id="fixture",
    document_version="v1",
    page_count=3,
    language="en",
    source_hash=sha256(RAW).hexdigest(),
    document_type="10k",
    financial_period=None,
)
PROFILE = dict(converter="geometry", converter_version="fixture", settings={})


def lines():
    result = []
    for n, row in enumerate(
        [
            ["Statements"],
            ["Results"],
            ["USD in millions except per-share amounts"],
            ["Year", "2021", "2020"],
            ["Other\nloss", "($1.20)", "$1.03"],
            ["Margin", "(2.40%)", "0.20%"],
            ["(1) Per share."],
        ]
    ):
        for j, text in enumerate(row):
            x, y = 110 * j, n * 15
            result.append(
                Line(
                    str(len(result)),
                    x,
                    y,
                    x + 50,
                    y + 9,
                    text,
                    [16, 12][n] if n < 2 else 10,
                    n < 2,
                    1,
                )
            )
    return result


class Fixture:
    name = "geometry"

    def convert_page(self, source, number, settings):
        assert source.read() == RAW
        return render(lines(), 400)


def page(root, number=1, **overrides):
    return convert_page(root, dict(META, **overrides), RAW, number, Fixture(), PROFILE)


def native():
    return dict(
        metadata=dict(
            META, converter="pymupdf-native-lines", conversion_revision="lines"
        ),
        page_numbers=[1],
        blocks=[
            dict(
                text=" " + l.text + " ",
                block_id=l.origin,
                page_number=1,
                bbox=[l.x, l.y, l.right, l.bottom],
            )
            for l in lines()
        ],
    )


def test_literal_grid_and_heading_path(tmp_path):
    doc = page(tmp_path)["document"]
    (table,) = [b for b in doc["blocks"] if b["kind"] == "table"]
    assert table["heading_path"] == ["Statements", "Results"]
    assert table["rows"][0]["header_candidate"]
    assert [c["header"] for c in table["columns"]] == ["Year", "2021", "2020"]
    for row, values in enumerate(
        [["Other\nloss", "($1.20)", "$1.03"], ["Margin", "(2.40%)", "0.20%"]], 2
    ):
        for col, val in enumerate(values):
            link = span(doc, table, row_id=f"r{row}", column_id=f"c{col}")
            assert resolve(doc, link) == table and link["text"] == val
    assert "USD in millions" in doc["markdown"]
    assert doc["blocks"][-1]["kind"] == "paragraph"
    assert doc["blocks"][-1]["text"] == "(1) Per share."
    assert len(line_index(native(), doc)) == len(lines())
    assert continuation(doc, page(tmp_path, 2)["document"])
    assert not continuation(doc, page(tmp_path, 3)["document"])
    with pytest.raises(ValueError):
        continuation(doc, page(tmp_path, 2, corpus="notebook84")["document"])


def test_two_column_order_is_column_major():
    data = [
        Line(
            f"{i}/{x}",
            x,
            i * 10,
            x + 140,
            i * 10 + 9,
            f"{x} {i} This long paragraph is financial narrative.",
            10,
            False,
        )
        for i in range(3)
        for x in (0, 230)
    ]
    layout = render(data, 400)
    assert [p["origin"] for p in layout.positions] == [
        "0/0",
        "1/0",
        "2/0",
        "0/230",
        "1/230",
        "2/230",
    ]
    assert "|" not in layout.markdown
    with pytest.raises(ValueError):
        render([], 400)


def test_position_receipt_recovery_and_namespace(tmp_path):
    class Empty(Fixture):
        def convert_page(self, *args):
            raise OSError("interruption")

    assert convert_page(tmp_path, META, RAW, 1, Empty(), PROFILE)["status"] == "failed"
    first = page(tmp_path)
    assert not first["resumed"]
    assert page(tmp_path)["document"] == first["document"]
    other = page(tmp_path, corpus="notebook84")
    assert other["resumed"]
    with pytest.raises(ValueError, match="identity"):
        line_index(native(), other["document"])
    path = tmp_path / "objects" / (first["receipt"]["object"] + ".json")
    obj = load_json(path)
    obj["layout"]["positions"][0]["start"] += 1
    save_json(obj, path)
    with pytest.raises(ValueError, match="Tampered"):
        page(tmp_path)


@pytest.mark.parametrize(
    "damage", ["revision", "page", "bbox", "offset", "cell", "line", "text"]
)
def test_changed_coordinates_cannot_transfer(tmp_path, damage):
    doc = page(tmp_path)["document"]
    table = next(b for b in doc["blocks"] if b["kind"] == "table")
    pos = table["source_lines"][-1]
    if damage == "revision":
        doc["metadata"]["dataset_revision"] = "revised"
    elif damage == "page":
        doc["page_numbers"] = [2]
    elif damage == "bbox":
        pos["bbox"][0] += 1
    elif damage == "offset":
        pos["end"] -= 1
    elif damage == "cell":
        pos["column_id"] = "c1"
    elif damage == "line":
        table["source_lines"].pop()
    else:
        table["text"] = table["text"].replace("0.20%", "0.21%")
    with pytest.raises(ValueError):
        line_index(native(), doc)


def test_evidence_join_is_literal_and_never_promotes_candidates(tmp_path):
    src, doc = native(), page(tmp_path)["document"]
    idx = line_index(src, doc)
    block = next(b for b in src["blocks"] if "$1.20" in b["text"])
    ref = dict(
        META,
        status="exact",
        witness=digest(src),
        conversion_revision="lines",
        original_index=0,
        page_number=1,
        spans=[span(src, block, 1, len(block["text"]) - 1)],
    )
    (link,) = transfer(ref, src, doc, idx)["links"]
    assert link["native"]["text"] == link["canonical"]["text"] == "($1.20)"
    assert link["enclosing_cell"]["column_id"] == "c1"
    assert link["bbox"] == block["bbox"]
    ref["spans"] = [span(src, block, 3, 7)]
    (link,) = transfer(dict(ref, status="verified_structural"), src, doc, idx)["links"]
    assert link["canonical"]["text"] == "1.20" and link["enclosing_cell"]
    for status in ("partial", "ambiguous", "unresolved", "page_only", "fuzzy"):
        assert not transfer(dict(ref, status=status), src, doc, idx)["links"]
    for field in ("witness", "source_hash", "conversion_revision", "original_index"):
        with pytest.raises(ValueError):
            transfer(dict(ref, **{field: 1}), src, doc, idx)
    damaged = deepcopy(ref)
    damaged["spans"][0]["text"] = "1.21"
    with pytest.raises(ValueError):
        transfer(damaged, src, doc, idx)
    assert gap_reason("42", doc) == "numeric_tokens_not_all_present"


def test_annotation_quality_metrics_keep_missing_pages():
    cell = dict(
        value="(5)",
        unit="USD",
        row=1,
        column=2,
        negative=True,
        period="2021",
        scale="millions",
        source_location="A",
    )
    g = dict(
        source_hash="hash",
        page_number=1,
        stratum="table",
        headings={"a": 1, "b": 2},
        text="AB",
        cells={"x": cell},
    )
    pred = dict(
        g,
        text="AC",
        headings={"b": 1},
        cells={"x": dict(cell, column=3, negative=False)},
    )
    obs = audit([g], [pred], 1, quality=True)["metrics"]
    assert (
        obs["heading_precision"]["value"] == 1 and obs["heading_recall"]["value"] == 0.5
    )
    assert obs["heading_f1"]["value"] == pytest.approx(2 / 3)
    assert obs["negative_preservation"] == dict(n=1, value=0)
    assert obs["cer"]["value"] == 0.5
    for field in (
        "heading_level_accuracy",
        "alignment",
        "negative",
        "column",
        "page_failure_rate",
    ):
        assert obs[field]["value"] == 0
    for field in ("row", "scale", "source_location", "value", "unit", "period"):
        assert obs[field] == dict(n=1, value=1)
    failure = audit([g], [], 1, quality=True)["metrics"]
    assert failure["heading_precision"]["value"] is None
    assert failure["page_failure_rate"]["value"] == 1
    assert failure["scale"]["value"] == 0
    assert "scale" not in audit([g], [pred], 1)["metrics"]


def test_reject_sample_drift_and_git_outputs(tmp_path):
    with pytest.raises(ValueError, match="sample"):
        partition({"pages": []})
    (tmp_path / ".git").write_text("gitdir: elsewhere", encoding="utf-8")
    with pytest.raises(ValueError, match="outside Git"):
        private_path(tmp_path / "new" / "private")


def test_blinded_and_evidence_jobs_cannot_reuse_stores(tmp_path):
    store = tmp_path / "store"
    claim_store(store, "quality")
    claim_store(store, "quality")
    with pytest.raises(ValueError, match="separate"):
        claim_store(store, "crosswalk")
    with pytest.raises(ValueError, match="empty"):
        claim_store(tmp_path, "quality")
