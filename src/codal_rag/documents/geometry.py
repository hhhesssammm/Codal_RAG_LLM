"""Conservative page geometry. Inputs are PDF glyphs, never tasks or annotations."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from statistics import median
import re


@dataclass(frozen=True)
class Line:
    origin: str
    x: float
    y: float
    right: float
    bottom: float
    text: str
    size: float
    bold: bool
    offset: int = 0

    @property
    def middle(self):
        return (self.y + self.bottom) / 2


@dataclass
class Layout:
    markdown: str
    positions: list
    warnings: list


def _rows(lines, tolerance):
    groups = []
    for line in sorted(lines, key=lambda l: (l.middle, l.x)):
        if not groups or abs(line.middle - groups[-1][0].middle) > tolerance:
            groups.append([])
        groups[-1].append(line)
    return [sorted(g, key=lambda l: l.x) for g in groups]


def _cells(row, gap):
    cells = []
    for line in row:
        if not cells or line.x - cells[-1][-1].right > gap:
            cells.append([])
        cells[-1].append(line)
    return cells


def _column_grid(rows, gap):
    """Match sparse rows to the modal full row. Never copy a header or fill a value."""
    cells = [_cells(r, gap) for r in rows]
    sizes = Counter(len(c) for c in cells)
    width = max(sizes, key=lambda n: (sizes[n], n))
    if (
        width < 2
        or width > 30
        or sizes[width] < 2
        or any(len(c) > width for c in cells)
    ):
        return None
    full = [r for r in cells if len(r) == width]
    starts = [median(r[i][0].x for r in full) for i in range(width)]
    ends = [median(r[i][-1].right for r in full) for i in range(width)]
    grid = []
    for row in cells:
        columns = [[] for _ in range(width)]
        last = -1
        for cell in row:
            costs = [
                min(abs(cell[0].x - x), abs(cell[-1].right - end))
                for x, end in zip(starts, ends)
            ]
            i = min(range(width), key=costs.__getitem__)
            if i <= last or costs[i] > max(36, 3 * gap):
                return None
            columns[i] = cell
            last = i
        grid.append(columns)
    return grid


def _narrative(rows, width):
    # A two-column narrative needs a persistent gutter and substantial prose on both sides.
    left = []
    right = []
    for row in rows:
        for l in row:
            if l.right < width * 0.51:
                left.append(l)
            elif l.x > width * 0.49:
                right.append(l)
            else:
                return None
    if all(
        len(side) >= 3 and median(len(l.text) for l in side) > 34
        for side in (left, right)
    ):
        return left + right
    return None


def render(lines, width, *, gap_em=1.35, row_em=0.38):
    if not lines:
        raise ValueError("No native text lines")
    body = Counter()
    for line in lines:
        body[round(line.size, 1)] += len(line.text)
    normal = max(body.most_common(1)[0][0], 1)
    gap = max(6, normal * gap_em)
    rows = _rows(lines, max(1.5, normal * row_em))
    output = []
    positions = []
    warnings = set()

    def emit(parts):
        text = ""
        for p in parts:
            if isinstance(p, str):
                text += p
                continue
            positions.append(
                dict(
                    origin=p.origin,
                    start=p.offset,
                    end=p.offset + len(p.text),
                    line=len(output) + 1,
                    column=len(text),
                    bbox=[p.x, p.y, p.right, p.bottom],
                )
            )
            text += p.text
        output.append(text)

    def paragraph(l):
        title = (
            len(l.text) <= 110
            and not l.text.endswith((".", ",", ";"))
            and any(c.isalpha() for c in l.text)
            and not re.match(r"^(?:\(\d+\)|\*|Note:)", l.text, re.I)
        )
        prefix = ""
        if title:
            if l.size >= normal * 1.45:
                prefix = "# "
            elif l.size >= normal * 1.13 or l.bold and l.text.isupper():
                prefix = "## "
            elif l.bold and l.size >= normal * 0.94:
                prefix = "### "
        emit([prefix, l])
        output.append("")

    def table(grid):
        for j, cells in enumerate(grid):
            parts = ["|"]
            for cell in cells:
                for i, l in enumerate(cell):
                    if i:
                        parts.append(" ")
                    parts.append(l)
                parts.append("|")
            emit(parts)
            if j == 0:
                output.append("|" + "---|" * len(cells))
        output.append("")

    i = 0
    while i < len(rows):
        if len(_cells(rows[i], gap)) < 2:
            for l in rows[i]:
                paragraph(l)
            i += 1
            continue
        end = i + 1
        while (
            end < len(rows)
            and rows[end][0].middle - rows[end - 1][0].middle < normal * 2.7
            and len(_cells(rows[end], gap)) >= 2
        ):
            end += 1
        run = rows[i:end]
        ordered = _narrative(run, width)
        grid = None if ordered else _column_grid(run, gap)
        if grid and not any("|" in l.text for r in run for l in r):
            table(grid)
            warnings.add("inferred_grid_review_header_and_alignment")
        else:
            if not ordered:
                warnings.add("unaligned_columns")
            for l in ordered or [l for r in run for l in r]:
                paragraph(l)
        i = end
    if len(positions) != len(lines) or len({p["origin"] for p in positions}) != len(
        lines
    ):
        raise ValueError("Dropped or repeated physical line")
    return Layout("\n".join(output), positions, sorted(warnings))


class Geometry:
    name = "geometry"

    def convert_page(self, source, number, settings):
        import pymupdf
        from hashlib import sha256
        from .locations import native_page

        with pymupdf.open(stream=source, filetype="pdf") as pdf:
            page = pdf[number - 1]
            native = native_page(
                {"source_hash": sha256(source.getbuffer()).hexdigest()}, page
            )
            groups = {
                b["number"]: b
                for b in page.get_text("dict", **native["metadata"]["configuration"])[
                    "blocks"
                ]
            }
            lines = []
            for b in native["blocks"]:
                spans = groups[b["source_block"]]["lines"][b["source_line"]]["spans"]
                dominant = max(spans, key=lambda s: len(s["text"]))
                text = b["text"]
                lines.append(
                    Line(
                        b["block_id"],
                        *b["bbox"],
                        text.strip(),
                        dominant["size"],
                        bool(dominant["flags"] & 16),
                        len(text) - len(text.lstrip()),
                    )
                )
            return render(lines, page.rect.width, **settings)


def logical_lines(raw, layout):
    """Distinguish embedded PDF line breaks from actual converter row boundaries."""
    lengths = Counter()
    for p in layout["positions"]:
        n = p["line"]
        lengths[n] = max(lengths[n], p["column"] + p["end"] - p["start"])
    lines = []
    start = 0
    while start <= len(raw):
        end = raw.find("\n", start + lengths[len(lines) + 1])
        if end < 0:
            lines.append(raw[start:])
            break
        lines.append(raw[start:end])
        start = end + 1
    return lines


def attach_positions(doc, layout, lines):
    """Bind logical lines to exact block and cell offsets, preserving embedded LF."""
    owners = {}
    physical = [1]
    for line in lines:
        physical.append(physical[-1] + 1 + line.count("\n"))
    for b in doc["blocks"]:
        pos = 0
        lo, hi = b["markdown_lines"]
        for n in range(lo, hi + 1):
            owners[n] = (b, pos)
            pos += len(lines[n - 1]) + 1
        b["markdown_lines"] = [physical[lo - 1], physical[hi] - 1]
    for p in layout["positions"]:
        n = p["line"]
        if n not in owners:
            raise ValueError("Untraceable logical line")
        b, base = owners[n]
        start = base + p["column"]
        end = start + p["end"] - p["start"]
        fragment = lines[n - 1][p["column"] : p["column"] + end - start]
        if len(fragment) != end - start or b["text"][start:end] != fragment:
            raise ValueError("Source diverges from canonical text")
        before = lines[n - 1][: p["column"]]
        p = dict(
            p,
            line=physical[n - 1] + before.count("\n"),
            column=len(before.split("\n")[-1]),
        )
        cell = {}
        if b["kind"] == "table":
            hits = [
                (r["row_id"], c["column_id"])
                for r in b["rows"]
                for c in r["cells"]
                if c["start"] <= start < end <= c["end"]
            ]
            if len(hits) != 1:
                raise ValueError("Untraceable table cell")
            cell = dict(row_id=hits[0][0], column_id=hits[0][1])
        b.setdefault("source_lines", []).append(
            dict(p, block_start=start, block_end=end, **cell)
        )
    for b in doc["blocks"]:
        if b["kind"] != "table":
            continue
        top = b["rows"][0]
        # The Markdown delimiter alone is not evidence that the first PDF row is a heading.
        candidate = bool(
            re.search(
                r"\b(?:19|20)\d{2}\b|\b(?:year|period|quarter|date|total)\b",
                " ".join(c["value"] for c in top["cells"]),
                re.I,
            )
        )
        top["header_candidate"] = candidate
        if not candidate:
            b["review_flags"].append("unconfirmed_header")
            for column in b["columns"]:
                column["header"] = None
    doc["layout_warnings"] = layout["warnings"]


def continuation(left, right):
    """Repeated period headers are review candidates, never a license to merge tables."""
    m, n = left["metadata"], right["metadata"]
    if any(
        m[k] != n[k]
        for k in (
            "source_hash",
            "corpus",
            "document_id",
            "document_version",
            "configuration_hash",
        )
    ):
        raise ValueError("Incompatible table provenance")
    if left["page_numbers"][-1] + 1 != right["page_numbers"][0]:
        return []
    return [
        (b["block_id"], c["block_id"])
        for b in left["blocks"]
        if b["kind"] == "table" and b["rows"][0]["header_candidate"]
        for c in right["blocks"]
        if c["kind"] == "table"
        and c["rows"][0]["header_candidate"]
        and b["columns"] == c["columns"]
    ]
