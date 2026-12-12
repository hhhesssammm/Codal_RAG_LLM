"""Parse the controlled Markdown once, without text normalization or PDF guesses."""

import re
from codal_rag.parsing.markdown import parse_heading, is_table_start, is_table_row
from codal_rag.evaluation.spans import evidence_id
from codal_rag.storage.json_io import digest


def rows(text):
    offset = 0
    result = []
    for i, line in enumerate(text.split("\n")):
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


def build(meta, pages):
    pages = list(pages)
    numbers = [n for n, _ in pages if n is not None]
    if len(set(numbers)) != len(numbers) or any(
        type(n) is not int or n < 1 for n in numbers
    ):
        raise ValueError("Invalid converter page numbering")
    blocks = []
    stack = []
    for page, markdown in pages:
        lines = markdown.splitlines()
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
                    len(blocks),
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
                block.update(table_id=bid, rows=rows(body))
            blocks.append(block)
    if not any(b["kind"] != "heading" for b in blocks):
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
