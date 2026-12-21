"""Atomic external preparation. Conversion and evaluation-only mapping are separate jobs."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import tempfile
from importlib.metadata import version

from codal_rag.storage.json_io import digest, load_json, save_json, save_once
from codal_rag.documents.audit import external_audit
from .conversion import utc
from .registry import Corpus, FL, Track
from .sources import check_snapshot, inventory, passages
from .evidence import mapping_report
from .review import paired


def destinations(*paths):
    resolved = [p.resolve() for p in paths]
    for i, a in enumerate(resolved):
        for b in resolved[:i]:
            if a == b or a in b.parents or b in a.parents:
                raise ValueError(
                    "Cache, source, conversion store and output must be separate"
                )


def prepare(action, root, cache, corpus, output, store=None):
    if action not in ("documents", "paired-audit", "map-evidence"):
        raise ValueError("Unknown job")
    if action == "paired-audit" and store is None:
        raise ValueError("Specify a separate conversion cache")
    if action == "paired-audit" and corpus is not Corpus.PAPER:
        raise ValueError("The fixed sample spans metadata360")
    if action != "documents" and version("pymupdf") != "2.2":
        raise ValueError("Use PyMuPDF 2.2 for this protocol")
    destinations(root, cache, output, *([store] if store else []))
    if output.exists() or output.is_symlink():
        raise FileExistsError("Use a new output directory")
    started = utc()
    manifest = check_snapshot(root, cache, corpus)
    inv = inventory(root, corpus)
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "stage"
        private = stage / "private"
        result = dict(
            action=action,
            corpus=corpus.value,
            documents=len(inv),
            pages=sum(m["page_count"] for m in inv.values()),
        )
        if action == "documents":
            public = stage / "runtime" / Track.SHARED.value / corpus.value
            save_json(
                dict(
                    corpus=corpus.value,
                    inventory=inv,
                    inventory_digest=digest(inv),
                    conversion_approved=False,
                ),
                public / "inventory.json",
            )
            result["finlfqa"] = {s: passages(root, stage, s) for s, _ in FL.splits}
        elif action == "map-evidence":
            result["financebench"] = mapping_report(root, cache, inv, private)
        else:
            result["audit"] = paired(cache, inv, store, private)
        from codal_rag.pipelines.research import package_fingerprint

        receipt = dict(
            version="external-documents/1",
            snapshot_hash=manifest,
            package_fingerprint=package_fingerprint(),
            started=started,
            completed=utc(),
            results=result,
            scoring=False,
            artifact_sha256={
                p.relative_to(stage).as_posix(): sha256(p.read_bytes()).hexdigest()
                for p in sorted(stage.rglob("*"))
                if p.is_file()
            },
        )
        save_json(
            dict(receipt, manifest_hash=digest(receipt)), private / "manifest.json"
        )
        if output.exists():
            raise FileExistsError("Fresh destination required")
        stage.rename(output)
    return result


def reviewed(args):
    record = load_json(args.annotations)
    packet = load_json(args.packet)
    result = external_audit(packet, record, expected_hash=args.packet_hash)
    save_once(
        dict(results=result, annotations=record, review_hash=digest(result)),
        args.output,
    )
    return result
