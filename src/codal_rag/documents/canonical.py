"""Parse the controlled Markdown once, without text normalization or PDF guesses."""

import re
from codal_rag.parsing.markdown import parse_heading, is_table_start, is_table_row
from codal_rag.evaluation.spans import evidence_id
from codal_rag.storage.json_io import digest


def rows(text, logical=None):
    offset = 0
    result = []
    for i, line in enumerate(text.split("\n") if logical is None else logical):
        row = dict(row_id=f"r{i}", start=offset, end=offset + len(line), cells=[])
        if i != 1:
            bars = [m.start() for m in re.finditer(r"(?<!\\)\|", line)]
            if line[: bars[0]].strip():
                bars.insert(0, -1)
            if line[bars[-1] + 1 :].strip():
                bars.append(len(line))
            for j, (a, b) in enumerate(zip(bars, bars[1:])):
                raw = line[a + 1 : b]
                start = offset + a + 1 + len(raw) - len(raw.lstrip())
                row["cells"].append(
                    dict(
                        column_id=f"c{j}",
                        start=start,
                        end=start + len(raw.strip()),
                        value=raw.strip(),
                    )
                )
        result.append(row)
        offset += len(line) + 1
    if len({len(r["cells"]) for r in result if r["cells"]}) > 1:
        raise ValueError("Ragged table requires review")
    return result


def build(meta, pages, *, external=False, logical=None):
    pages = list(pages)
    numbers = [n for n, _ in pages if n is not None]
    if len(set(numbers)) != len(numbers) or any(
        type(n) is not int or n < 1 for n in numbers
    ):
        raise ValueError("Invalid converter page numbering")
    blocks = []
    stack = []
    previous = None
    for page, markdown in pages:
        if external and previous is not None and page != previous + 1:
            stack.clear()
        previous = page
        first = len(blocks)
        lines = markdown.splitlines() if logical is None else logical[page]
        if logical is not None and (not external or "\n".join(lines) != markdown):
            raise ValueError("Invalid converter boundaries")
        i = 0
        while i < len(lines):
            if not lines[i].strip():
                i += 1
                continue
            start = i
            heading = parse_heading(lines[i])
            if heading:
                kind = "heading"
                while stack and stack[-1][0] >= heading[0]:
                    stack.pop()
                i += 1
            elif is_table_start(lines, i):
                kind = "table"
                i += 2
                while i < len(lines) and is_table_row(lines[i]):
                    i += 1
            else:
                kind = "paragraph"
                i += 1
                while (
                    i < len(lines)
                    and lines[i].strip()
                    and not parse_heading(lines[i])
                    and not is_table_start(lines, i)
                ):
                    i += 1
            body = "\n".join(lines[start:i])
            bid = digest(
                [
                    meta["document_id"],
                    meta["document_version"],
                    meta["source_hash"],
                    page,
                    [meta["conversion_revision"], len(blocks) - first]
                    if external
                    else len(blocks),
                    body,
                ]
            )[:24]
            if heading:
                stack.append((*heading, bid))
            block = dict(
                block_id=bid,
                kind=kind,
                text=body,
                page_number=page,
                markdown_lines=[start + 1, i],
                heading_path=[s[1] for s in stack],
                section_id=stack[-1][2] if stack else None,
                parent_section_id=stack[-2][2] if len(stack) > 1 else None,
            )
            if heading:
                block["level"] = heading[0]
            if kind == "table":
                block.update(
                    table_id=bid,
                    rows=rows(body, lines[start:i] if logical is not None else None),
                )
            blocks.append(block)
    if not blocks or (not external and not any(b["kind"] != "heading" for b in blocks)):
        raise ValueError("No searchable report content")
    return dict(
        metadata=meta,
        page_numbers=[n for n, _ in pages],
        blocks=blocks,
        markdown="\n\n".join(md for _, md in pages),
        schema_version=1,
    )


def span(doc, block, start=0, end=None, row_id=None, column_id=None):
    text = block["text"]
    if row_id is not None:
        row = next((x for x in block["rows"] if x["row_id"] == row_id), None)
        if not row or not row["cells"]:
            raise ValueError("Invalid source row")
        part = (
            row
            if column_id is None
            else next((c for c in row["cells"] if c["column_id"] == column_id), None)
        )
        if not part:
            raise ValueError("Invalid source column")
        start, end = part["start"], part["end"]
    elif column_id is not None:
        raise ValueError("Cell requires row")
    end = len(text) if end is None else end
    if not 0 <= start < end <= len(text) or not text[start:end].strip():
        raise ValueError("Empty or invalid source span")
    meta = doc["metadata"]
    s = dict(
        document_id=meta["document_id"],
        document_version=meta["document_version"],
        block_id=block["block_id"],
        start=start,
        end=end,
        page_number=block["page_number"],
        table_id=block.get("table_id"),
        row_id=row_id,
        column_id=column_id,
        text=text[start:end],
    )
    return dict(s, evidence_id=evidence_id(s))


def resolve(doc, s):
    block = next((b for b in doc["blocks"] if b["block_id"] == s["block_id"]), None)
    if not block:
        raise ValueError("Missing canonical block")
    expected = span(
        doc, block, s["start"], s["end"], s.get("row_id"), s.get("column_id")
    )
    if expected != s:
        raise ValueError("Source coordinates or quotation changed")
    return block


def matching_view(text):
    """Collapse whitespace only. Each character maps back to [start, end) in raw text."""
    pieces = list(re.finditer(r"\s+|\S", text))
    return "".join(" " if m[0].isspace() else m[0] for m in pieces), [
        m.span() for m in pieces
    ]


def external_document(meta, pages, *, logical=None):
    """Extend the ordinary CDM without changing the contracted Persian parser."""
    for k in (
        "benchmark",
        "dataset_revision",
        "corpus",
        "document_id",
        "document_version",
        "source_hash",
        "conversion_revision",
        "converter",
        "converter_version",
        "language",
    ):
        if not isinstance(meta.get(k), str) or not meta[k].strip():
            raise ValueError(f"Missing provenance field {k}")
    pages = list(pages)
    numbers = [n for n, _ in pages]
    if (
        not numbers
        or any(
            type(n) is not int or n < 1 or n > meta["page_count"] or not md.strip()
            for n, md in pages
        )
        or numbers != sorted(numbers)
    ):
        raise ValueError("Invalid or empty external page")
    # Retain exact converter output. Only standardize Markdown table delimiter widths.
    prepared = []
    for number, raw in pages:
        if logical is not None:
            prepared.append((number, raw))
            continue
        lines = raw.splitlines()
        for i, line in enumerate(lines):
            if (
                i
                and is_table_row(lines[i - 1])
                and re.fullmatch(r"\s*\|(?:\s*:?-+:?\s*\|){2,}\s*", line)
            ):
                lines[i] = re.sub(r"-+", lambda m: "-" * max(3, len(m[0])), line)
        prepared.append((number, "\n".join(lines)))
    doc = build(meta, prepared, external=True, logical=logical)
    doc["raw_pages"] = [dict(page_number=n, text=t) for n, t in pages]
    previous = None
    for b in doc["blocks"]:
        body = b["text"]
        b["matching_text"] = matching_view(body)[0]
        b["review_flags"] = []
        # Preserve lexical cues verbatim. Never infer units or periods for adjacent cells.
        b["financial_cues"] = [
            dict(text=m[0], start=m.start(), end=m.end())
            for m in re.finditer(
                r"(?i)\b(?:thousands?|millions?|billions?|per share|FY ?\d{2,4}|(?:19|20)\d{2}|USD|EUR|GBP)\b|[$£€%]|\([$£€]?\d[\d,.]*%?\)",
                body,
            )
        ]
        if b["kind"] == "heading" and re.search(
            r"balance sheets?|cash flows?|statements? of", body, re.I
        ):
            b["statement_heading"] = body

        if (
            re.search(r"<(?:table|td|th)\b", body, re.I)
            or "rowspan=" in body
            or "colspan=" in body
        ):
            grid = _explicit_grid(body)
            if grid is None:
                b["review_flags"].append("html_or_merged_table_requires_review")
            else:
                cells, width = grid
                b.update(
                    kind="table",
                    table_id=b["block_id"],
                    rows=cells,
                    columns=[
                        dict(column_id=f"c{j}", header=None) for j in range(width)
                    ],
                )
                b["review_flags"].append("explicit_cell_spans_require_review")
                continue
        if b["kind"] == "paragraph" and re.match(
            r"^(?:\(\d+\)|\*|Note\s+\d+)", body, re.I
        ):
            b["review_flags"].append("possible_footnote")
        if b["kind"] != "table":
            continue
        header = [c["value"] for c in b["rows"][0]["cells"]]
        b["columns"] = [dict(column_id=f"c{i}", header=t) for i, t in enumerate(header)]
        for row in b["rows"]:
            values = [c["value"] for c in row["cells"]]
            if values:
                row["header_candidate"] = values == header
                if any(re.search(r"<br\s*/?>", v, re.I) for v in values):
                    b["review_flags"].append("multiline_or_collapsed_rows")
                if any(re.fullmatch(r"Col\d+", v) for v in values):
                    b["review_flags"].append("possible_synthetic_header")
                if "" in values:
                    b["review_flags"].append("empty_or_merged_cell")
        if (
            previous
            and previous["page_number"] + 1 == b["page_number"]
            and previous["columns"] == b["columns"]
        ):
            b["possible_continuation_of"] = previous["table_id"]
            b["review_flags"].append("repeated_header_across_pages")
        b["review_flags"] = sorted(set(b["review_flags"]))
        previous = b
    return doc


def passage_block(namespace, revision, ticker, text, identity):
    """An original supplied slot, including whitespace. Never assert a PDF location."""
    if type(text) is not str:
        raise ValueError("Missing paragraph text")
    return dict(
        block_id=digest([namespace, revision, ticker, identity, text]),
        kind="paragraph",
        text=text,
        matching_text=" ".join(text.split()),
        page_number=None,
        heading_path=[],
        section_id=None,
        parent_section_id=None,
        blank=not text.strip(),
    )


def _explicit_grid(body):
    """Only explicit plain HTML cells. Keep one origin per merged cell and raw offsets."""
    table = re.fullmatch(r"\s*<table(?:\s[^>]*)?>(.*?)</table>\s*", body, re.I | re.S)
    if not table:
        return None
    grid = []
    occupied = set()
    width = 0
    for i, r in enumerate(re.finditer(r"<tr\b[^>]*>(.*?)</tr>", body, re.I | re.S)):
        cells = []
        j = 0
        for c in re.finditer(r"<(td|th)\b([^>]*)>([^<]*)</\1>", r[1], re.I | re.S):
            while (i, j) in occupied:
                j += 1
            size = []
            for attr in ("rowspan", "colspan"):
                found = re.search(
                    rf"""\b{attr}\s*=\s*['"]?(\d+)['"]?(?:\s|$)""", c[2], re.I
                )
                if attr in c[2].lower() and not found:
                    return None
                size.append(int(found[1]) if found else 1)
            height, cols = size
            if not (1 <= height <= 1000 and 1 <= cols <= 200) or height * cols > 10000:
                return None
            extent = {
                (row, col) for row in range(i, i + height) for col in range(j, j + cols)
            }
            if occupied & extent:
                return None
            occupied.update(extent)
            value = c[3].strip()
            offset = r.start(1) + c.start(3) + len(c[3]) - len(c[3].lstrip())
            cells.append(
                dict(
                    column_id=f"c{j}",
                    start=offset,
                    end=offset + len(value),
                    value=value,
                    row_span=height,
                    column_span=cols,
                    header=c[1].lower() == "th",
                )
            )
            j += cols
            width = max(width, j)
        if not cells or len(cells) != len(re.findall(r"<t[dh]\b", r[1], re.I)):
            return None
        grid.append(dict(row_id=f"r{i}", start=r.start(), end=r.end(), cells=cells))
    if (
        not grid
        or len(occupied) != len(grid) * width
        or any(i >= len(grid) for i, _ in occupied)
    ):
        return None
    return grid, width
