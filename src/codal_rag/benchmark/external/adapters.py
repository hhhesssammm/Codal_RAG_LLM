"""Lossless, private adapters. No normalization of input IDs, annotations or positions."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Iterable
from typing import Any

from .registry import (
    Document,
    EvaluationRecord,
    FB,
    FL,
    FL_IDS,
    Identity,
    Integrity,
    Issue,
    MappingStatus,
    Release,
)

INVALID_STRUCTURE = {
    Issue.INVALID,
    Issue.RANGE,
    Issue.NULL,
    Issue.EMPTY,
    Issue.DUPLICATE,
    Issue.UNSUPPORTED,
    Issue.MISSING,
    Issue.QUESTION,
    Issue.CONTEXT,
    Issue.INFERENCE,
}
BAD_TARGET = {Issue.DUPLICATE, Issue.QUESTION, Issue.MISSING}


def _text(v: Any) -> bool:
    return type(v) is str and bool(v.strip())


def _integrity(
    flags: set[Issue],
    mapping: MappingStatus,
    metrics: list[str],
    *,
    original: bool = False,
    supplied: bool = False,
) -> Integrity:
    if not original:
        flags.add(Issue.DOCUMENT)
    return Integrity(
        imported=True,
        structurally_valid=flags.isdisjoint(INVALID_STRUCTURE),
        document_available=original,
        supplied_context_available=supplied,
        mapping=mapping,
        evidence_mappable=mapping == MappingStatus.PARAGRAPH,
        eligible_metrics=tuple(metrics) if flags.isdisjoint(BAD_TARGET) else (),
        fully_evaluable=False,
        flags=tuple(sorted(flags, key=lambda x: x.value)),
    )


def _records(items: Iterable[dict], spec: Release, split: str, field: str):
    rows = list(items)
    if split not in dict(spec.splits):
        raise ValueError("Unknown official split")
    counts = Counter(
        (type(x.get(field)), x.get(field))
        for x in rows
        if type(x.get(field)) in (int, str)
    )
    for raw in rows:
        key = raw.get(field)
        flags = set()
        if (spec == FB and not _text(key)) or (
            spec == FL and (type(key) != int or key not in FL_IDS[split])
        ):
            flags.add(Issue.QUESTION)
        elif counts[type(key), key] > 1:
            flags.add(Issue.DUPLICATE)
        if not _text(raw.get("question")):
            flags.add(Issue.QUESTION)
        if not _text(raw.get("answer")):
            flags.add(Issue.MISSING)
        yield raw, Identity(spec.name, spec.revision, split, key), flags


def catalog(
    rows: Iterable[dict],
    inventory: dict,
    available: set[str],
    *,
    selected: set[str] | None = None,
) -> dict[str, Document]:
    groups = defaultdict(list)
    for row in rows:
        groups[row["doc_name"]].append(row)
    result = {}
    for name, group in groups.items():
        pin = inventory.get(name, {})
        flags = []
        active = selected is None or name in selected
        present = active and name in available and bool(pin)
        if active and not present:
            flags.append(Issue.DOCUMENT)
        if len(group) > 1:
            flags.append(Issue.DUPLICATE)
            if any(row != group[0] for row in group[1:]):
                flags.append(Issue.CONFLICT)
        result[name] = Document(
            name,
            tuple(sorted({r["company"] for r in group})),
            tuple(sorted({r["doc_period"] for r in group})),
            active,
            present,
            tuple(flags),
            pin.get("sha256"),
            pin.get("pages"),
            tuple(group),
        )
    return result


def financebench(
    items: Iterable[dict], docs: dict[str, Document]
) -> list[EvaluationRecord]:
    records = []
    for row, key, flags in _records(items, FB, "OPEN_SOURCE", "financebench_id"):
        if row.get("dataset_subset_label") != key.split or not _text(
            row.get("question_type")
        ):
            flags.add(Issue.UNSUPPORTED)
        names = []
        pages = []
        if _text(row.get("doc_name")):
            names.append(row["doc_name"])
        else:
            flags.add(Issue.MISSING)
        evidence = row.get("evidence")
        if not isinstance(evidence, list) or not evidence:
            flags.add(Issue.EMPTY if evidence == [] else Issue.MISSING)
            evidence = []
        for ev in evidence:
            if not isinstance(ev, dict) or not _text(ev.get("doc_name")):
                flags.add(Issue.INVALID)
                continue
            name = ev["doc_name"]
            names.append(name)
            page = ev.get("evidence_page_num")
            doc = docs.get(name)
            if (
                type(page) != int
                or not _text(ev.get("evidence_text"))
                or not _text(ev.get("evidence_text_full_page"))
            ):
                flags.add(Issue.INVALID)
            elif page < 0 or (
                doc and doc.page_count is not None and page >= doc.page_count
            ):
                flags.add(Issue.RANGE)
            elif doc and doc.available:
                pages.append((name, page))
        names = list(dict.fromkeys(names))
        present = bool(names) and all(n in docs and docs[n].available for n in names)
        if any(n not in docs for n in names):
            flags.add(Issue.MISSING)
        if any(Issue.CONFLICT in docs[n].flags for n in names if n in docs):
            flags.add(Issue.CONFLICT)
        periods = tuple(
            sorted({y for n in names if n in docs for y in docs[n].periods})
        )
        companies = tuple(
            dict.fromkeys([row["company"]] if _text(row.get("company")) else [])
        )
        if not companies or any(
            row.get("company") not in docs[n].companies for n in names if n in docs
        ):
            flags.add(Issue.CONFLICT)
        if not flags.isdisjoint(
            {Issue.INVALID, Issue.RANGE, Issue.EMPTY, Issue.MISSING}
        ):
            mapping = MappingStatus.PARTIAL if pages else MappingStatus.INVALID
        elif not present:
            mapping = MappingStatus.PARTIAL if pages else MappingStatus.UNAVAILABLE
        else:
            mapping = MappingStatus.PAGE
        metrics = ["answer_text"]
        if mapping is MappingStatus.PAGE and Issue.CONFLICT not in flags:
            metrics.extend(("human_answer_label", "page_recall"))
        records.append(
            EvaluationRecord(
                key,
                companies,
                periods,
                tuple(names),
                row,
                _integrity(flags, mapping, metrics, original=present),
                len(pages),
                pages_zero_based=tuple(pages),
            )
        )
    return records


def _decode(value: Any):
    if not isinstance(value, str):
        return None
    try:
        return json.loads(value)
    except ValueError:
        return None


def _references(
    clauses: list[dict], context: dict, flags: set[Issue]
) -> tuple[int, MappingStatus]:
    resolved = 0
    broken = False
    for clause in clauses:
        evidence = clause.get("evidence")
        if not isinstance(evidence, dict):
            flags.add(Issue.NULL if evidence is None else Issue.INVALID)
            broken = True
            continue
        if set(evidence) != set(context):
            flags.add(Issue.INVALID)
            broken = True
        for ticker, indices in evidence.items():
            if not isinstance(indices, list):
                flags.add(Issue.NULL if indices is None else Issue.INVALID)
                broken = True
                continue
            for index in indices:
                if index is None:
                    flags.add(Issue.NULL)
                elif type(index) != int or ticker not in context:
                    flags.add(Issue.INVALID)
                elif not 0 <= index < len(context[ticker]):
                    flags.add(Issue.RANGE)
                elif not context[ticker][index].strip():
                    flags.add(Issue.INVALID)
                else:
                    resolved += 1
                    continue
                broken = True
    if not resolved:
        flags.add(Issue.EMPTY)
        return 0, MappingStatus.INVALID
    return resolved, MappingStatus.PARTIAL if broken else MappingStatus.PARAGRAPH


def finlfqa(items: Iterable[dict], split: str) -> list[EvaluationRecord]:
    records = []
    for row, key, flags in _records(items, FL, split, "id"):
        ctx = _decode(row.get("context"))
        if (
            not isinstance(ctx, dict)
            or len(ctx) != 2
            or not all(
                _text(k)
                and isinstance(v, list)
                and any(_text(t) for t in v)
                and all(type(t) == str for t in v)
                for k, v in ctx.items()
            )
        ):
            flags.add(Issue.CONTEXT)
            ctx = {}
        if any(not t.strip() for v in ctx.values() for t in v):
            flags.add(Issue.BLANK)
        clauses = _decode(row.get("clauses"))
        if (
            not isinstance(clauses, list)
            or not clauses
            or not all(isinstance(c, dict) for c in clauses)
        ):
            flags.add(Issue.MISSING)
            clauses = []
        ids = {c["cid"] for c in clauses if type(c.get("cid")) is int}
        if len(ids) != len(clauses):
            flags.add(Issue.UNSUPPORTED)
        for c in clauses:
            if not _text(c.get("clause")):
                flags.add(Issue.MISSING)
            refs = c.get("inference")
            if not isinstance(refs, list) or any(
                type(i) != int or i not in ids for i in refs
            ):
                flags.add(Issue.INFERENCE)
            for name in ("professional knowledge", "code", "code_execution_result"):
                if not isinstance(c.get(name), str):
                    flags.add(Issue.NULL if c.get(name) is None else Issue.UNSUPPORTED)
        resolved, mapping = _references(clauses, ctx, flags)
        numbers = row.get("numerical_values")
        metrics = ["answer_text", "rougeL", "bertscore"]
        if numbers == []:
            flags.add(Issue.NUMBERS)
        elif not isinstance(numbers, list) or not all(
            type(v) in (int, float) for v in numbers
        ):
            flags.add(Issue.UNSUPPORTED)
        else:
            metrics.append("numerical_values")
        if mapping is MappingStatus.PARAGRAPH:
            metrics.append("paragraph_attribution")
        knowledge = row.get("professional knowledge list")
        if not isinstance(knowledge, list) or not all(_text(v) for v in knowledge):
            flags.add(Issue.UNSUPPORTED)
        else:
            # Mirror the released inclusion rule only to identify coverage issues.
            gold = {
                v
                for c in clauses
                if isinstance(v := c.get("professional knowledge"), str) and len(v) > 10
            }
            if gold and gold.issubset(knowledge):
                metrics.append("knowledge_recall")
            elif gold:
                flags.add(Issue.KNOWLEDGE)
        if not ctx:
            metrics = []
        records.append(
            EvaluationRecord(
                key,
                tuple(ctx),
                (),
                (),
                row,
                _integrity(flags, mapping, metrics, supplied=bool(ctx)),
                resolved,
                tuple((k, tuple(v)) for k, v in ctx.items()),
                tuple(clauses),
            )
        )
    return records
