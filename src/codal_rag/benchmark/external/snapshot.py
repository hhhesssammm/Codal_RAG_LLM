"""Build an immutable, local data snapshot. Never run the model or an evaluator."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import tempfile

from codal_rag.storage.json_io import digest, load_json, save_json
from .acquisition import SOURCES, documents, pins, verified
from .adapters import catalog, financebench, finlfqa
from .overlap import audit_overlap
from .registry import (
    VERSION,
    REGISTRY,
    LIMITS,
    Corpus,
    EvaluationRecord,
    Issue,
    Track,
    applicable,
    FB,
    FL,
)
from .runtime import project, passage_pool


def summary(rows: list[EvaluationRecord]) -> dict:
    states = [r.integrity for r in rows]
    valid = {
        s: sum(getattr(i, s) for i in states)
        for s in (
            "imported",
            "structurally_valid",
            "document_available",
            "supplied_context_available",
            "evidence_mappable",
            "fully_evaluable",
        )
    }
    tracks = REGISTRY[rows[0].key.benchmark].tracks
    return dict(
        **valid,
        unique_ids=len({r.key.original_id for r in rows}),
        evidence_mapping=dict(Counter(i.mapping.value for i in states)),
        resolving_references=sum(r.resolving_references for r in rows),
        metric_eligible=sum(bool(i.eligible_metrics) for i in states),
        metric_inputs_by_track={
            t.value: dict(Counter(m for r in rows for m in applicable(r, t)))
            for t in tracks
        },
        flags=dict(Counter(f.value for i in states for f in i.flags)),
        blank_slots=sum(
            not text.strip() for r in rows for _, ps in r.context for text in ps
        ),
        clauses=sum(len(r.clauses) for r in rows),
    )


def _read(cache: Path):
    # No HTTP fallback. Never import an unverified artifact.
    paths = {k: verified(a, cache) for k, a in SOURCES.items()}

    def lines(name):
        return [
            json.loads(x) for x in paths[name].read_text(encoding="utf-8").splitlines()
        ]

    questions, metadata, merged = map(lines, ("questions", "metadata", "merged"))
    splits = {name: load_json(paths[name]) for name, _ in FL.splits}
    if (
        len(questions) != FB.splits[0][1]
        or len(metadata) != 361
        or len(merged) != len(questions)
        or any(len(splits[k]) != n for k, n in FL.splits)
    ):
        raise ValueError("Pinned release record count mismatch")
    inventory = pins()
    if {q["doc_name"] for q in questions} != {
        n for n, p in inventory.items() if p["public"]
    } or {r["doc_name"] for r in metadata} != set(inventory):
        raise ValueError("Corpus definition drift")
    return questions, metadata, merged, splits, inventory


def _publishable(rows: list[EvaluationRecord]) -> bool:
    # Preserve the entire private split. A bad public key or missing input blocks
    # export of that split rather than silently dropping a record.
    return not any(
        set(r.integrity.flags) & {Issue.DUPLICATE, Issue.QUESTION, Issue.CONTEXT}
        for r in rows
    )


def _write(cache: Path, root: Path, corpus: Corpus) -> dict:
    questions, metadata, merged, splits, inventory = _read(cache)
    assets = documents(corpus)
    available = set()
    for name, asset in assets.items():
        try:
            verified(asset, cache)
        except FileNotFoundError:
            continue
        available.add(name)
    docs = catalog(metadata, inventory, available, selected=set(assets))
    fb = financebench(questions, docs)
    # Strictly compare merged public data, never resolving contested rows by order.
    matches = sum(
        len(doc.metadata_rows) == 1 and {**q, **doc.metadata_rows[0]} == other
        for q, other in zip(questions, merged)
        for doc in [docs[q["doc_name"]]]
    )
    if matches != len(questions):
        raise ValueError(
            "Cross-source verification failed. Retain cached originals for review."
        )
    fl = {s: finlfqa(items, s) for s, items in splits.items()}
    overlap = audit_overlap(fl["validation"], fl["test"])
    private = root / "private"
    public = root / "runtime"
    save_json(overlap.pop("labels"), private / "overlap-labels.json")
    save_json([asdict(d) for d in docs.values()], private / "document-inventory.json")
    save_json([asdict(r) for r in fb], private / "financebench.json")
    # Document membership is common to the entire pool. Never join question keys here.
    if assets and _publishable(fb) and len(available) == len(assets):
        folder = public / Track.SHARED.value / corpus.value
        save_json(
            [dict(name=n, sha256=assets[n].sha256) for n in sorted(available)],
            folder / "documents.json",
        )
        save_json(
            [project(r, Track.SHARED, corpus=corpus) for r in fb],
            folder / "questions.json",
        )
    for split, rows in fl.items():
        save_json([asdict(r) for r in rows], private / f"finlfqa-{split}.json")
        if not _publishable(rows):
            continue
        for track in (Track.SUPPLIED, Track.DERIVED):
            folder = public / track.value / split
            save_json([project(r, track) for r in rows], folder / "questions.json")
            if track is Track.DERIVED:
                save_json(passage_pool(rows, split), folder / "passages.json")
    conflicts = {k: d.periods for k, d in docs.items() if Issue.CONFLICT in d.flags}
    report = dict(
        version=VERSION,
        limits=dict(LIMITS),
        corpus=corpus.value,
        documents=dict(
            metadata_rows=len(metadata),
            unique_names=len(docs),
            selected=len(assets),
            available=len(available),
            missing_in_selection=sorted(set(assets) - available),
            outside_selection=len(docs) - len(assets),
            conflicting_periods=conflicts,
            original_finlfqa_filings="unidentified",
            verified_merged_rows=matches,
        ),
        exported_question_sets=sorted(
            f.relative_to(public).as_posix() for f in public.rglob("questions.json")
        ),
        financebench=summary(fb),
        finlfqa={s: summary(rows) for s, rows in fl.items()},
        overlap=overlap,
    )
    save_json(report, private / "integrity.json")
    from codal_rag.pipelines.research import package_fingerprint

    manifest = dict(
        package_fingerprint=package_fingerprint(),
        version=VERSION,
        corpus=corpus.value,
        registry={k: asdict(v) for k, v in REGISTRY.items()},
        sources={k: asdict(v) for k, v in SOURCES.items()},
        pdf_inventory_hash=digest(inventory),
        output_sha256={
            f.relative_to(root).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in sorted(root.rglob("*.json"))
        },
        selected_pdfs={k: asdict(v) for k, v in assets.items()},
        verified_documents=sorted(available),
        limits=dict(LIMITS),
    )
    save_json(
        dict(**manifest, manifest_hash=digest(manifest)), private / "manifest.json"
    )
    return report


def import_snapshot(cache: Path, output: Path, corpus: Corpus) -> dict:
    """Stage whole snapshots and refuse existing destinations, including empty directories."""
    cache = cache.resolve()
    output = output.resolve()
    if cache == output or cache in output.parents or output in cache.parents:
        raise ValueError("Keep cache and snapshot separate")
    if output.exists():
        raise FileExistsError("Choose a fresh snapshot destination")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "snapshot"
        result = _write(cache, stage, corpus)
        if output.exists():
            raise FileExistsError("Snapshot already exists")
        stage.rename(output)
    return result
