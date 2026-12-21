"""Private source-location diagnostics. No chunk, answer or approximate-match dependencies."""

from __future__ import annotations

import re

from .canonical import matching_view, span, resolve
from codal_rag.storage.json_io import digest

STATUSES = (
    "exact",
    "verified_structural",
    "partial",
    "ambiguous",
    "page_only",
    "unresolved",
)


def page_number(original, count):
    if type(original) is not int or not 0 <= original < count:
        raise ValueError("Invalid original page index")
    return original + 1


def native_page(meta, page):
    """Native text lines only. Preserve PDF stream order, line boxes and literal text."""
    import pymupdf

    number = page.number + 1
    settings = dict(
        flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES, sort=False
    )
    revision = digest(["pdf-line/1", pymupdf.__version__, settings])
    blocks = []
    for group in page.get_text("dict", **settings)["blocks"]:
        for i, line in enumerate(group.get("lines", [])):
            text = "".join(s["text"] for s in line["spans"])
            if not text.strip():
                continue
            bid = digest(
                [meta["source_hash"], revision, number, group["number"], i, text]
            )[:24]
            blocks.append(
                dict(
                    block_id=bid,
                    kind="paragraph",
                    page_number=number,
                    heading_path=[],
                    section_id=None,
                    parent_section_id=None,
                    source_block=group["number"],
                    source_line=i,
                    bbox=list(line["bbox"]),
                    text=text,
                    matching_text=" ".join(text.split()),
                )
            )
    provenance = dict(
        meta,
        converter="pymupdf-native-lines",
        converter_version=pymupdf.__version__,
        configuration=settings,
        conversion_revision=revision,
    )
    return dict(
        schema_version=1,
        metadata=provenance,
        blocks=blocks,
        page_numbers=[number],
        markdown="\n".join(b["text"] for b in blocks),
    )


def _units(blocks):
    for b in blocks:
        if b["kind"] == "table":
            for row in b["rows"]:
                for cell in row["cells"]:
                    if cell["value"].strip():
                        yield (
                            b,
                            cell["value"],
                            cell["start"],
                            row["row_id"],
                            cell["column_id"],
                        )
        else:
            yield b, b["text"], 0, None, None


def _view(blocks):
    parts = []
    offsets = []
    pos = 0
    for b, text, base, row, col in _units(blocks):
        norm, ranges = matching_view(text)
        if not norm.strip():
            continue
        lead = len(norm) - len(norm.lstrip())
        norm = norm.strip()
        parts.append(norm)
        offsets.append(
            (pos, pos + len(norm), b, base, row, col, ranges[lead : lead + len(norm)])
        )
        pos += len(norm) + 1
    return " ".join(parts), offsets


def _boundaries(hay, start, end):
    before = hay[start - 1 : start] if start else ""
    after = hay[end : end + 1]
    if before and hay[start].isalnum() and before.isalnum():
        return False
    if after and hay[end - 1].isalnum() and after.isalnum():
        return False
    if hay[start].isdigit() and re.search(r"[$€£¥(−+-]\s*$|[.,]$", hay[:start]):
        return False
    if hay[end - 1].isdigit() and re.match(
        r"\s*[)%]|\s+(?:thousand|million|billion|trillion)s?\b", hay[end:], re.I
    ):
        return False
    if (
        hay[end - 1].isdigit()
        and after
        and (after in ")%" or (after in ".," and hay[end + 1 : end + 2].isdigit()))
    ):
        return False
    return True


def _find(doc, views, needle):
    candidates = {}
    for mode, (hay, offsets) in views:
        start = hay.find(needle)
        while start >= 0:
            end = start + len(needle)
            if _boundaries(hay, start, end):
                spans = []
                for lo, hi, b, base, row, col, ranges in offsets:
                    if hi <= start or lo >= end:
                        continue
                    a = base + ranges[max(0, start - lo)][0]
                    z = base + ranges[min(hi, end) - lo - 1][1]
                    if row is not None:
                        # Keep a cell coordinate only for a complete cell.
                        whole = span(doc, b, row_id=row, column_id=col)
                        if (whole["start"], whole["end"]) != (a, z):
                            spans = []
                            break
                        s = whole
                    else:
                        s = span(doc, b, a, z)
                    resolve(doc, s)
                    spans.append(s)
                if (
                    spans
                    and " ".join(" ".join(s["text"].split()) for s in spans) == needle
                ):
                    candidates.setdefault(
                        tuple(s["evidence_id"] for s in spans),
                        dict(order=mode, spans=spans),
                    )
            start = hay.find(needle, start + 1)
    return list(candidates.values())


def locate(doc, zero_based, quote):
    """Certify only a unique, complete, literal or whitespace-equivalent round trip."""
    meta = doc["metadata"]
    try:
        n = page_number(zero_based, meta["page_count"])
    except ValueError as exc:
        return dict(status="unresolved", reason=str(exc), spans=[])
    if n not in doc["page_numbers"] or not isinstance(quote, str) or not quote.strip():
        return dict(status="unresolved", reason="missing page or quotation", spans=[])
    blocks = [b for b in doc["blocks"] if b["page_number"] == n]
    views = [("original", _view(blocks))]
    if blocks and all("bbox" in b for b in blocks):
        layout = sorted(blocks, key=lambda b: (round(b["bbox"][1] / 3), b["bbox"][0]))
        if layout != blocks:
            views.append(("row_order", _view(layout)))
    complete = _find(doc, views, " ".join(quote.split()))
    if len(complete) > 1:
        return dict(
            status="ambiguous",
            reason="multiple complete source positions",
            spans=[],
            candidates=complete,
        )
    if complete:
        hit = complete[0]
        exact = len(hit["spans"]) == 1 and hit["spans"][0]["text"] == quote
        return dict(
            status="exact" if exact else "verified_structural",
            reason="unique literal span"
            if exact
            else "unique lossless whitespace or layout join",
            **hit,
        )
    # A fragment can aid review, never promote it to a gold span.
    lines = sorted(
        {" ".join(x.split()) for x in quote.splitlines() if len(x.strip()) >= 32},
        key=lambda x: (-len(x), x),
    )
    for line in lines:
        c = _find(doc, views, line)
        if len(c) == 1:
            return dict(
                status="partial", reason="unique fragment only", candidates=c, spans=[]
            )
    return dict(
        status="page_only",
        reason="no native text" if not blocks else "no complete or unique line match",
        spans=[],
    )
