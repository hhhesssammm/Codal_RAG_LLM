"""Exact source intervals. Offsets are Unicode code points in a versioned block."""

from codal_rag.storage.json_io import digest

KEY = ("document_id", "document_version", "block_id", "table_id", "row_id", "column_id")


def location(s):
    if (
        any(not s.get(k) for k in KEY[:3])
        or any(type(s.get(k)) is not int for k in ("start", "end"))
        or not 0 <= s["start"] < s["end"]
    ):
        raise ValueError("Invalid source coordinates")
    return tuple(s.get(k) for k in KEY)


def evidence_id(s):
    return digest([location(s), s["start"], s["end"]])


def intervals(gold, hits):
    key = location(gold)
    for h in hits:
        c = h.get("chunk", h)
        if (
            c.get("document_id") != key[0]
            or c.get("document_version", key[1]) != key[1]
        ):
            continue
        for span in c.get("source_spans", []):
            if location(span) == key:
                lo = max(gold["start"], span["start"])
                hi = min(gold["end"], span["end"])
                if hi > lo:
                    yield lo, hi


def covers(gold, hits):
    cursor = gold["start"]
    for start, end in sorted(intervals(gold, hits)):
        if start > cursor:
            break
        cursor = max(cursor, end)
    return cursor >= gold["end"]


def complete(sets, hits):
    return any(s and all(covers(g, hits) for g in s) for s in sets)
