"""Private development/test dependence labels. Never passed to runtime."""

from __future__ import annotations

from collections import Counter
import unicodedata
from codal_rag.storage.json_io import digest
from .registry import EvaluationRecord, FL


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def features(row: EvaluationRecord) -> dict[str, set]:
    ctx = dict(row.context)
    texts = {
        (ticker, normalize(p)) for ticker, ps in row.context for p in ps if p.strip()
    }
    q = row.raw.get("question")
    return dict(
        id={row.key.original_id},
        question={normalize(q)} if isinstance(q, str) else set(),
        ticker=set(ctx),
        pairs={tuple(sorted(ctx))} if ctx else set(),
        contexts={digest(ctx)} if ctx else set(),
        paragraph={p for _, p in texts},
        ticker_paragraph=texts,
    )


def audit_overlap(
    validation: list[EvaluationRecord], test: list[EvaluationRecord]
) -> dict:
    groups = []
    for rows, split in [(validation, "validation"), (test, "test")]:
        if any(
            (r.key.benchmark, r.key.revision, r.key.split)
            != (FL.name, FL.revision, split)
            for r in rows
        ):
            raise ValueError("Overlap requires original splits")
        groups.append([features(r) for r in rows])
    dev, final = groups
    if not dev or not final:
        raise ValueError("Both splits required")
    train = {name: set().union(*(row[name] for row in dev)) for name in dev[0]}
    shared = {
        name: train[name].intersection(set().union(*(row[name] for row in final)))
        for name in train
    }
    counts = Counter()
    labels = []
    for r, f in zip(test, final):
        match = {name: len(f[name] & values) for name, values in shared.items()}
        counts.update({k: int(v > 0) for k, v in match.items()})
        labels.append(dict(original_id=r.key.original_id, intersections=match))
    return dict(
        distinct_shared={k: len(v) for k, v in shared.items()},
        test_rows_with_overlap=dict(counts),
        labels=labels,
        text_rule="NFKC, casefold, collapse whitespace. Exclude blank paragraphs. Complete contexts retain original paragraph order and text with sorted ticker keys.",
    )
