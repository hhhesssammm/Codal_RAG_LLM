"""Private, hand-specified references for synthetic-markdown/1. No runtime imports this module."""

import json
from codal_rag.benchmark.external.adapters import finlfqa
from codal_rag.benchmark.integration import (
    THESIS,
    SHARED,
    SUPPLIED,
    DERIVED,
    FIXTURE_VERSION,
)
from codal_rag.documents.canonical import span
from codal_rag.storage.json_io import digest


def verified(level, items):
    if not items:
        raise ValueError("Empty fixture relevance")
    return dict(level=level, items=items, verified=True, complete=True)


def _fin_reference(question):
    rid = question.original_id
    clauses = (
        [
            ("Nexa sales were USD 12 million.", [0], []),
            ("Orbis sales were USD 11 million.", [], [0]),
        ]
        if rid == 0
        else [("Nexa reported higher freight costs.", [2], [])]
    )
    return dict(
        id=rid,
        question=question.text,
        answer="\n".join(c[0] for c in clauses),
        context=json.dumps(dict(question.context)),
        numerical_values=[12, 11] if rid == 0 else [],
        **{"professional knowledge list": []},
        clauses=json.dumps(
            [
                dict(
                    cid=i,
                    clause=text,
                    evidence={"NEX": a, "ORB": b},
                    inference=[],
                    code="",
                    code_execution_result="",
                    **{"professional knowledge": ""},
                )
                for i, (text, a, b) in enumerate(clauses)
            ]
        ),
    )


def references(view):
    """The target list and evidence coordinates are independent of retrieved ranks."""
    if not view.synthetic or view.revision != FIXTURE_VERSION:
        raise ValueError("Fixture keys required")
    s = view.selection
    if s.track == SUPPLIED:
        rows = finlfqa([_fin_reference(q) for q in view.questions], s.split)
        return {r.key.original_id: dict(answer=r.raw["answer"]) for r in rows}, rows
    if s.track == DERIVED:
        targets = {
            ("NEX", "Nexa sales were USD 12 million in 2023."): 0,
            ("ORB", "Orbis sales were USD 11 million in 2023."): 0,
            ("NEX", "Nexa reported higher freight costs."): 1,
        }
        docs = {d["metadata"]["document_id"]: d for d in view.documents}
        rows = {}
        for q in view.questions:
            items = []
            for (ticker, text), rid in targets.items():
                if q.original_id == rid:
                    key = digest([s.track, view.revision, s.split, ticker, text])
                    doc = docs[key]
                    items.append(span(doc, doc["blocks"][0]))
            rows[q.original_id] = dict(
                answer=_fin_reference(q)["answer"],
                relevance=dict(passage=verified("passage", items)),
            )
        return rows, []
    if s.track == THESIS:
        (doc,) = view.documents
        (block,) = [b for b in doc["blocks"] if b["kind"] == "paragraph"]
        rows = {}
        for rid, value in (
            ("demo-fa-1", "۲۰ میلیون ریال"),
            ("demo-fa-2", "۱۲ میلیون ریال"),
        ):
            i = block["text"].index(value)
            item = span(doc, block, i, i + len(value))
            rows[rid] = dict(
                answer=value,
                relevance={
                    k: verified(k, [item]) for k in ("document", "passage", "span")
                },
            )
        return rows, []
    if s.track != SHARED:
        raise ValueError("Unsupported fixture")
    docs = {d["metadata"]["document_id"]: d for d in view.documents}
    rows = {}
    for rid, a, b, y in (
        ("demo-en-1", "NEX-2023", "ORB-2023", "Orbis USD 11 million in 2023."),
        ("demo-en-2", "NEX-2023", "NEX-2022", "Nexa USD 10 million in 2022."),
    ):
        items = []
        for key in (a, b):
            doc = docs[key]
            (block,) = [b for b in doc["blocks"] if b["kind"] == "paragraph"]
            items.append(span(doc, block))
        rows[rid] = dict(
            answer="Nexa USD 12 million in 2023. " + y,
            relevance={k: verified(k, items) for k in ("document", "span")},
        )
    return rows, []
