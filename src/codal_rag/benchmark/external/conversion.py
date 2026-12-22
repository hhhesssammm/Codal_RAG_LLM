"""Independent of benchmark targets. Only selected pages enter the paired audit."""

from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO
from time import perf_counter

from codal_rag.documents.geometry import (
    Geometry,
    Layout,
    attach_positions,
    logical_lines,
)
from codal_rag.documents.ingestion import ADAPTERS, Archive
from codal_rag.storage.json_io import digest, load_json, save_json, save_once


PROFILES = {
    "geometry": (
        {"pymupdf": "2.2"},
        dict(gap_em=1.35, row_em=0.38),
        "native-line-grid/1",
    ),
    "docling": (
        {
            "docling-slim": "2.158.0",
            "docling-core": "2.110.0",
            "docling-parse": "7.29.1",
        },
        dict(
            parser_threads=1, generate_page_images=False, generate_picture_images=False
        ),
        "NativePdfPipeline",
    ),
    "pymupdf4llm": (
        {
            "pymupdf": "2.2",
            "pymupdf4llm": "2.2",
            "pymupdf-layout": "2.2",
            "onnxruntime": "1.32.0",
        },
        dict(table_strategy="lines_strict", table_output="markdown", force_text=True),
        "rules-page-headers-no-layout-no-ocr",
    ),
}


def pinned(name):
    packages, settings, mode = PROFILES[name]
    if any(version(k) != v for k, v in packages.items()):
        raise ValueError(f"{name} requires pinned conversion dependencies {packages}")
    adapter = Geometry() if name == "geometry" else ADAPTERS[name]()
    return adapter, dict(
        converter=name,
        converter_version="1"
        if name == "geometry"
        else packages["docling-slim" if name == "docling" else name],
        packages=packages,
        settings=settings,
        mode=mode,
        profile="external-pdf/1",
    )


def utc():
    return datetime.now(timezone.utc).isoformat()


def convert_page(store, meta, raw, number, adapter, profile):
    """Atomic per-document/page receipts. Only Markdown is shared across corpus namespaces."""
    sha = sha256(raw).hexdigest()
    if (
        sha != meta["source_hash"]
        or type(number) is not int
        or not 1 <= number <= meta["page_count"]
    ):
        raise ValueError("Source bytes or page mismatch")
    if adapter.name != profile["converter"]:
        raise ValueError("Wrong converter")
    identity = dict(source_hash=sha, page_number=number, profile=profile)
    key = digest(identity)
    base = store / sha
    checkpoint = base / (key + ".json")
    if (store / "objects").is_symlink():
        raise ValueError("Unsafe conversion store")
    if checkpoint.is_symlink() or base.is_symlink():
        raise ValueError("Unsafe conversion checkpoint")
    resumed = checkpoint.exists()
    if resumed:
        receipt = load_json(checkpoint)
        seal = receipt.pop("hash")
        if digest(receipt) != seal or receipt["identity"] != identity:
            raise ValueError("Invalid converter checkpoint")
        obj = receipt["object"]
        if len(obj) != 64 or any(c not in "0123456789abcdef" for c in obj):
            raise ValueError("Invalid conversion object")
        obj_path = store / "objects" / (obj + ".json")
        if obj_path.is_symlink():
            raise ValueError("Unsafe conversion object")
        artifact = load_json(obj_path)
        if digest(artifact) != obj or artifact["key"] != key:
            raise ValueError("Tampered conversion object")
        markdown = artifact["markdown"]
    else:
        started = perf_counter()
        try:
            extracted = adapter.convert_page(BytesIO(raw), number, profile["settings"])
            markdown = (
                extracted.markdown if isinstance(extracted, Layout) else extracted
            )
            if not isinstance(markdown, str) or not markdown.strip():
                raise ValueError("No native page text")
        except Exception as exc:
            failure = dict(
                identity=identity,
                failed_at=utc(),
                error=type(exc).__name__,
                reason=str(exc)[:240],
                seconds=perf_counter() - started,
            )
            save_json(failure, base / "failures" / (digest(failure) + ".json"))
            return dict(status="failed", **failure)
        artifact = dict(key=key, markdown=markdown)
        if isinstance(extracted, Layout):
            artifact["layout"] = dict(
                positions=extracted.positions, warnings=extracted.warnings
            )
        obj = digest(artifact)
        target = store / "objects" / (obj + ".json")
        if target.exists():
            if load_json(target) != artifact:
                raise ValueError("Conversion collision")
        else:
            save_once(artifact, target)
        receipt = dict(
            identity=identity,
            object=obj,
            converted_at=utc(),
            seconds=perf_counter() - started,
        )
        save_once(dict(**receipt, hash=digest(receipt)), checkpoint)
    provenance = dict(
        meta,
        **profile,
        configuration_hash=digest(profile),
        conversion_revision=digest([key, obj]),
    )
    result = dict(receipt=receipt, resumed=resumed)
    try:
        if adapter.name == "geometry":
            lines = logical_lines(markdown, artifact["layout"])
            doc = Archive.external(
                provenance, [(number, markdown)], logical={number: lines}
            )
            attach_positions(doc, artifact["layout"], lines)
        else:
            doc = Archive.external(provenance, [(number, markdown)])
    except ValueError as exc:
        # Keep the raw Markdown and an explicit exclusion if the CDM cannot represent a page.
        return dict(**result, status="unsupported", reason=str(exc), markdown=markdown)
    return dict(**result, status="converted", document=doc)


def correct_page(store, document, markdown, *, prior_hash, reviewer, reason, revision):
    """Append a reviewed correction without modifying the cached extraction."""
    if digest(document) != prior_hash or not all(
        isinstance(s, str) and s.strip() for s in (reviewer, reason, revision)
    ):
        raise ValueError("Stale conversion or missing review")
    (page,) = document["page_numbers"]
    meta = document["metadata"]
    history = meta.get("corrections", [])
    if revision in {h["revision"] for h in history}:
        raise ValueError("Duplicate correction revision")
    entry = dict(
        previous=prior_hash,
        revision=revision,
        reviewer=reviewer,
        reason=reason,
        original_conversion=meta["conversion_revision"],
        markdown_hash=digest(markdown),
    )
    new = Archive.external(
        dict(meta, corrections=[*history, entry], conversion_revision=digest(entry)),
        [(page, markdown)],
    )
    save_once(
        dict(previous=document, document=new, reviewed_at=utc()),
        store / "corrections" / (digest([prior_hash, revision]) + ".json"),
    )
    return new
