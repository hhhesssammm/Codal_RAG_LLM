"""Verify the Phase 1 boundary before reading any document or attribution."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import tempfile
import re
from collections import Counter

from codal_rag.documents.canonical import passage_block
from codal_rag.storage.json_io import digest, load_json, save_json
from . import acquisition, snapshot
from .registry import Corpus, FB, FL, Track

ACCEPTED = {
    "notebook84": "73c886b9da0bf9de403377a81724789741ceb29bc577f860347674d536aa693c",
    "metadata360": "1cfd18928a368cc31cf5fda0024e82c9c3e19a167723c13cdbb54c0e42f11c30",
}


def check_snapshot(root: Path, cache: Path, corpus: Corpus):
    """Reconstruct expected artifacts from pinned bytes, independent of user-supplied hashes."""
    if corpus not in (Corpus.PAPER, Corpus.NOTEBOOK):
        raise ValueError("Select an explicit PDF corpus")
    manifest = load_json(root / "private/manifest.json")
    claimed = manifest.pop("manifest_hash")
    if manifest["corpus"] != corpus.value or digest(manifest) != claimed:
        raise ValueError("Phase 1 corpus or manifest changed")
    if any(p.is_symlink() for p in root.rglob("*")):
        raise ValueError("Snapshot symlink refused")
    with tempfile.TemporaryDirectory() as tmp:
        expected = Path(tmp) / "expected"
        snapshot.import_snapshot(cache, expected, corpus)
        other = load_json(expected / "private/manifest.json")
        current = other.pop("manifest_hash")
        if claimed not in (ACCEPTED[corpus.value], current):
            raise ValueError(
                "Unrecognized snapshot revision. Reimport using this release."
            )
        if claimed == ACCEPTED[corpus.value]:
            other["package_fingerprint"] = manifest["package_fingerprint"]
        if manifest != other or set(manifest["verified_documents"]) != set(
            acquisition.documents(corpus)
        ):
            raise ValueError(
                "Phase 1 snapshot and pinned sources disagree or PDF missing"
            )
    files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    if files != set(manifest["output_sha256"]) | {"private/manifest.json"}:
        raise ValueError("Unexpected snapshot contents")
    for rel, expected_hash in manifest["output_sha256"].items():
        if sha256((root / rel).read_bytes()).hexdigest() != expected_hash:
            raise ValueError("Snapshot artifact mismatch")
    return claimed


def inventory(root, corpus):
    """No question, annotation or target document join. Use only the shared membership list."""
    metadata = {
        r["name"]: r for r in load_json(root / "private/document-inventory.json")
    }
    membership = load_json(
        root / "runtime" / Track.SHARED.value / corpus.value / "documents.json"
    )
    assets = acquisition.documents(corpus)
    if {r["name"]: r["sha256"] for r in membership} != {
        n: a.sha256 for n, a in assets.items()
    }:
        raise ValueError("Membership mismatch")
    result = {}
    for name, asset in assets.items():
        doc = metadata[name]
        rows = doc["metadata_rows"]

        def unique(key):
            values = {r.get(key) for r in rows}
            return next(iter(values)) if len(values) == 1 else None

        result[name] = dict(
            benchmark=FB.name,
            dataset_revision=FB.revision,
            corpus=corpus.value,
            document_id=name,
            document_version=FB.git_revision,
            source_hash=asset.sha256,
            source_url=asset.url,
            provider_link=unique("doc_link"),
            page_count=doc["page_count"],
            language=FB.language,
            company=unique("company"),
            document_type=unique("doc_type"),
            period_candidates=doc["periods"],
            report_year=unique("doc_period"),
            financial_year=None,
            financial_period=None,
            publication_date=None,
            filing_id=None,
            ticker=None,
            industry=None,
            available=doc["available"],
            provenance="verified_source_bytes",
            metadata_issues=doc["flags"],
            metadata_rows=rows,
        )
    return result


def supplied(task, split):
    if (task["benchmark"], task["revision"], task["track"], task["split"]) != (
        FL.name,
        FL.revision,
        Track.SUPPLIED.value,
        split,
    ):
        raise ValueError("Supplied context release mismatch")
    return ordered_slots(task["original_id"], task["context"], split, FL.revision)


def ordered_slots(rid, context, split, revision):
    companies = []
    if len(context) != 2:
        raise ValueError("Two companies required")
    for ticker, paragraphs in context.items():
        if not isinstance(paragraphs, list) or not paragraphs:
            raise ValueError("Missing paragraph list")
        blocks = []
        for i, text in enumerate(paragraphs):
            block = passage_block(
                Track.SUPPLIED.value, revision, ticker, text, [split, rid, i]
            )
            blocks.append(dict(block, paragraph_index=i))
        companies.append(dict(ticker=ticker, blocks=blocks))
    return dict(original_id=rid, companies=companies)


def derived(item, split):
    return passage_entry(item, split, FL.revision)


def passage_entry(item, split, revision):
    ns = Track.DERIVED.value
    key = digest([ns, revision, split, item["ticker"], item["text"]])
    if key != item["passage_id"] or not item["text"].strip():
        raise ValueError("Incorrect derived passage")
    return dict(
        ticker=item["ticker"],
        passage_id=key,
        block=passage_block(ns, revision, item["ticker"], item["text"], key),
    )


def attribution_links(record, task):
    """Retain the upstream clause coordinate tree even for null or invalid links."""
    lookup = {c["ticker"]: c["blocks"] for c in task["companies"]}
    if task["original_id"] != record["key"]["original_id"]:
        raise ValueError("Wrong attribution join")
    links = []
    for clause in record["clauses"]:
        evidence = clause.get("evidence")
        refs = []
        if isinstance(evidence, dict):
            for ticker, indices in evidence.items():
                slots = lookup.get(ticker, [])
                for i in indices if isinstance(indices, list) else [None]:
                    b = slots[i] if type(i) is int and 0 <= i < len(slots) else None
                    status = (
                        "invalid" if not b else "blank" if b["blank"] else "addressable"
                    )
                    refs.append(
                        dict(
                            ticker=ticker,
                            index=i,
                            block_id=b and b["block_id"],
                            status=status,
                        )
                    )
        links.append(dict(cid=clause.get("cid"), original=evidence, refs=refs))
    return dict(original_id=task["original_id"], clauses=links)


def passages(root, output, split):
    runtime = root / "runtime"
    supplied_ns = Track.SUPPLIED.value
    derived_ns = Track.DERIVED.value
    tasks = [
        supplied(t, split)
        for t in load_json(runtime / supplied_ns / split / "questions.json")
    ]
    pool = [
        derived(i, split)
        for i in load_json(runtime / derived_ns / split / "passages.json")
    ]
    for ns, items in ((supplied_ns, tasks), (derived_ns, pool)):
        save_json(
            dict(
                namespace=ns,
                split=split,
                benchmark=FL.name,
                dataset_revision=FL.revision,
                language=FL.language,
                source_hash=acquisition.SOURCES[split].sha256,
                filing_id=None,
                full_document_available=False,
                items=items,
            ),
            output / "runtime" / ns / split / "blocks.json",
        )
    refs = {
        r["key"]["original_id"]: r
        for r in load_json(root / "private" / f"finlfqa-{split}.json")
    }
    links = [attribution_links(refs[t["original_id"]], t) for t in tasks]
    save_json(links, output / "private" / f"attributions-{split}.json")
    blocks = [b for task in tasks for c in task["companies"] for b in c["blocks"]]
    return dict(
        records=len(tasks),
        slots=len(blocks),
        blank=sum(b["blank"] for b in blocks),
        derived=len(pool),
        full_documents_verified=0,
        explicit_accession_slots=sum(
            bool(re.search(r"\b\d{10}-\d{2}-\d{6}\b", b["text"])) for b in blocks
        ),
        sec_archive_slots=sum("sec.gov/archives" in b["text"].lower() for b in blocks),
        links=dict(
            Counter(r["status"] for a in links for c in a["clauses"] for r in c["refs"])
        ),
    )
