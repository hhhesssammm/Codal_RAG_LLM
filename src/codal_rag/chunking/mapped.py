"""Build shared source windows before adding any retrieval representation."""

from dataclasses import dataclass
import re
from codal_rag.storage.json_io import digest
from codal_rag.evaluation.spans import evidence_id


class Offsets:
    def __init__(self, tokenizer=None):
        self.tokenizer = tokenizer

    def __call__(self, text):
        if self.tokenizer is None:
            return [m.span() for m in re.finditer(r"\S+", text)]
        return [
            (a, b)
            for a, b in self.tokenizer(
                text, add_special_tokens=False, return_offsets_mapping=True
            )["offset_mapping"]
            if b > a
        ]


@dataclass(frozen=True)
class Piece:
    block: dict
    start: int
    end: int

    @property
    def text(self):
        return self.block["text"][self.start : self.end]


def fragments(pieces, left, right):
    offset = 0
    for p in pieces:
        a = max(0, left - offset)
        b = min(len(p.text), right - offset)
        if a < b:
            yield Piece(p.block, p.start + a, p.start + b)
        offset += len(p.text) + 1


def windows(pieces, offsets, size, overlap):
    text = "\n".join(p.text for p in pieces)
    tokens = offsets(text)
    for i in range(0, len(tokens), size - overlap):
        j = min(i + size, len(tokens))
        left = tokens[i][0] if i else 0
        right = tokens[j][0] if j < len(tokens) else len(text)
        if right > left:
            yield list(fragments(pieces, left, right))
        if j == len(tokens):
            break


def structured(pieces, offsets, size):
    pending = []

    def fits(items):
        return len(offsets("\n".join(p.text for p in items))) <= size

    for p in pieces:
        if pending and (
            p.block["section_id"] != pending[0].block["section_id"]
            or p.block["kind"] == "table"
            or not fits(pending + [p])
        ):
            yield pending
            pending = []
        if p.block["kind"] != "table":
            if fits([p]):
                pending.append(p)
            else:
                yield from windows([p], offsets, size, 0)
        elif fits([p]):
            yield [p]
        else:
            rows = p.block["rows"]
            header = Piece(p.block, 0, rows[1]["end"])
            group = [header]
            if len(rows) < 3:
                raise ValueError("Oversized table header")
            for row in rows[2:]:
                part = Piece(p.block, row["start"], row["end"])
                if not fits([header, part]):
                    raise ValueError("Wide table row requires source review")
                if not fits(group + [part]):
                    yield group
                    group = [header]
                group.append(part)
            yield group
    if pending:
        yield pending


def coordinates(meta, p):
    b = p.block
    root = dict(
        document_id=meta["document_id"],
        document_version=meta["document_version"],
        block_id=b["block_id"],
        page_number=b["page_number"],
        table_id=b.get("table_id"),
    )
    yield dict(root, start=p.start, end=p.end)
    for row in b.get("rows", []):
        if row["end"] <= p.start or row["start"] >= p.end:
            continue
        for part in [row] + row["cells"]:
            start = max(part["start"], p.start)
            end = min(part["end"], p.end)
            if start < end:
                yield dict(
                    root,
                    row_id=row["row_id"],
                    column_id=part.get("column_id"),
                    start=start,
                    end=end,
                )


def chunks(doc, boundary, settings, offsets):
    meta = doc["metadata"]
    size = settings.chunk_tokens - settings.metadata_reserve
    pieces = [
        Piece(b, 0, len(b["text"])) for b in doc["blocks"] if b["kind"] != "heading"
    ]
    batches = (
        windows(pieces, offsets, size, settings.overlap)
        if boundary == "fixed"
        else structured(pieces, offsets, size)
    )
    for parts in batches:
        spans = [s for p in parts for s in coordinates(meta, p)]
        for source in spans:
            source["evidence_id"] = evidence_id(source)
        paths = list(
            dict.fromkeys(
                " > ".join(p.block["heading_path"])
                for p in parts
                if p.block["heading_path"]
            )
        )
        yield dict(
            document_id=meta["document_id"],
            document_version=meta["document_version"],
            company=meta["company"],
            financial_period=meta["financial_period"],
            year=meta["financial_year"],
            symbol=meta["symbol"],
            **({"language": "en"} if meta.get("language") == "en" else {}),
            chunk_id=digest([boundary, spans])[:24],
            text="\n".join(p.text for p in parts),
            source_spans=spans,
            heading_path=paths,
        )
