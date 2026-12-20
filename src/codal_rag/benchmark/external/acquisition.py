"""Acquire immutable artifacts into a local cache outside runtime projections."""

from __future__ import annotations

import hashlib
import re
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor

from codal_rag.storage.json_io import digest, load_json
from .registry import Corpus, FB, FL


@dataclass(frozen=True)
class Artifact:
    url: str
    sha256: str
    size: int

    def path(self, cache: Path) -> Path:
        if not re.fullmatch("[a-f0-9]{64}", self.sha256):
            raise ValueError("Bad artifact digest")
        return cache / "objects" / self.sha256


BASE = f"https://raw.githubusercontent.com/{FB.github}/{FB.git_revision}/"
HF = "https://huggingface.co/datasets/"
SOURCES = {
    "questions": Artifact(
        BASE + "data/financebench_open_source.jsonl",
        "a5a2aa673e573e55675fc3c0f9aa38c1cf59d2abc91edb077534f71f10a71877",
        929848,
    ),
    "metadata": Artifact(
        BASE + "data/financebench_document_information.jsonl",
        "1c69127783879de8cdadb159d2181f39bc3123b8e0ebf74031c3969d69189575",
        88781,
    ),
    "merged": Artifact(
        f"{HF}{FB.dataset}/resolve/{FB.revision}/financebench_merged.jsonl",
        "7a1c81789e0fd2f1c37057a7ec0097756d726b05e7228e68e57db8e18c54fd0b",
        958087,
    ),
    "validation": Artifact(
        f"{HF}{FL.dataset}/resolve/{FL.revision}/data/validation.json",
        "83dbadda0cadc202c47d3ae9622e014d5851dabc9c77837d81be1b0a729a62c5",
        4874306,
    ),
    "test": Artifact(
        f"{HF}{FL.dataset}/resolve/{FL.revision}/data/test.json",
        "ea0de3b1bfa2a75553c8c0bea38a9512038c65f3b41d3d6724a84e97883f2515",
        12505787,
    ),
}


# Digest of the parsed inventory, independent of platform line endings.
INVENTORY_HASH = "03f943420961aff5267183df2ad3cfb5868e08b951253e23088db258d6da805e"


def pins() -> dict:
    entries = load_json(Path(__file__).with_name("financebench-pdfs.json"))
    if digest(entries) != INVENTORY_HASH:
        raise ValueError("Document inventory checksum mismatch")
    if len(entries) != 360 or sum(v["public"] for v in entries.values()) != 84:
        raise ValueError("Invalid FinanceBench document inventory")
    return entries


def documents(corpus: Corpus) -> dict[str, Artifact]:
    if not isinstance(corpus, Corpus):
        raise ValueError("Expected a corpus namespace")
    if corpus is Corpus.NONE:
        return {}
    return {
        name: Artifact(
            BASE + "pdfs/" + quote(name, safe="") + ".pdf", v["sha256"], v["bytes"]
        )
        for name, v in pins().items()
        if corpus is Corpus.PAPER or v["public"]
    }


def _copy(source, asset: Artifact, target=None) -> None:
    h = hashlib.sha256()
    size = 0
    while part := source.read(1 << 18):
        size += len(part)
        if size > asset.size:
            raise ValueError("Artifact exceeds pinned length")
        h.update(part)
        if target is not None:
            target.write(part)
    if size != asset.size or h.hexdigest() != asset.sha256:
        raise ValueError(f"Checksum mismatch for {asset.sha256}")


def verified(asset: Artifact, cache: Path) -> Path:
    path = asset.path(cache)
    if path.is_symlink():
        raise ValueError("Unexpected symlink in cache")
    with path.open("rb") as stream:
        _copy(stream, asset)
    return path


def fetch(asset: Artifact, cache: Path, *, repair: bool = False) -> Path:
    """Only vetted registry URLs are passed here. A failed transfer never replaces cached bytes."""
    path = asset.path(cache)
    if path.is_symlink():
        raise ValueError("Unexpected symlink in cache")
    if path.exists():
        try:
            return verified(asset, cache)
        except ValueError:
            if not repair:
                raise
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        tmp = Path(fp.name)
    try:
        with tmp.open("wb") as target, urlopen(asset.url, timeout=90) as stream:
            _copy(stream, asset, target)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return path


def acquire(cache: Path, corpus: Corpus, *, repair: bool = False) -> dict:
    inventory = documents(corpus)

    def install(asset):
        return fetch(asset, cache, repair=repair)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(install, [*SOURCES.values(), *inventory.values()]))
    return dict(
        verified_sources=len(SOURCES), verified_pdfs=len(inventory), corpus=corpus.value
    )
