"""Bounded paired diagnostics, always private and independent of question data."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import tempfile
import time

from codal_rag.storage.json_io import digest, load_json, save_json, save_once
from .acquisition import documents, verified
from .conversion import pinned, convert_page, utc
from .registry import Corpus
from .review import SAMPLE_HASH, observe, measurements
from .sampling import preflight
from .sources import check_snapshot, inventory

PROFILES = ("docling", "pymupdf4llm", "geometry")
VERSION = "financebench-quality/2"
# All three previously inspected pages belong to development. Freeze before any new outputs.
KNOWN = {("AES_2015_10K", 263), ("BOEING_2021_10K", 99), ("AMD_2017_10K", 228)}


def partition(design):
    if digest(design) != SAMPLE_HASH:
        raise ValueError("Frozen 60-page sample changed")
    pages = design["pages"]
    ordered = sorted(
        pages,
        key=lambda p: (
            (p["document_id"], p["page_number"]) not in KNOWN,
            digest(["fb-02b-split/1", p["source_hash"], p["page_number"]]),
        ),
    )
    dev = {p["source_hash"] for p in ordered[:12]}
    return [
        dict(p, group="development" if p["source_hash"] in dev else "heldout")
        for p in pages
    ]


def _peak_mib():
    import sys

    if sys.platform == "win32":
        import psutil

        return psutil.Process().memory_info().peak_wset / 2**20
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
        2**20 if sys.platform == "darwin" else 1024
    )


def _worker(folder, cache, store, name):
    """One fresh interpreter per profile. No layout inference, delegated tools or OCR."""
    import sys

    if "onnxruntime" in sys.modules:
        raise RuntimeError("Run diagnostics in a fresh process")
    sys.modules["onnxruntime"] = None
    started = time.perf_counter()
    plan = load_json(folder / "plan.json")
    jobs = partition(plan["design"])
    assets = documents(Corpus.PAPER)
    adapter, profile = pinned(name)
    timings = []
    for i, job in enumerate(jobs, 1):
        key = job["document_id"]
        raw = verified(assets[key], cache).read_bytes()
        t = time.perf_counter()
        result = convert_page(
            store, plan["metadata"][key], raw, job["page_number"], adapter, profile
        )
        timings.append(
            dict(
                slot=i,
                seconds=time.perf_counter() - t,
                resumed=result.get("resumed", False),
                status=result["status"],
                original_seconds=result.get("receipt", result).get("seconds"),
            )
        )
        save_json(result, folder / name / f"{i:02}.json")
    save_json(
        dict(
            measurements=timings,
            wall_seconds=time.perf_counter() - started,
            profile=profile,
            peak_process_mib=_peak_mib(),
        ),
        folder / name / "timing.json",
    )


def _compare(folder, root, cache, store, inventory):
    import subprocess
    import sys
    import pymupdf

    design = preflight(cache, inventory)
    jobs = partition(design)
    metadata = {p["document_id"]: inventory[p["document_id"]] for p in jobs}
    save_json(dict(design=design, metadata=metadata), folder / "plan.json")
    timing = {}
    for name in PROFILES:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "codal_rag.benchmark.external.quality",
                str(folder),
                str(cache),
                str(store),
                name,
            ],
            check=True,
        )
        timing[name] = load_json(folder / name / "timing.json")
    assets = documents(Corpus.PAPER)
    pages = []
    for i, job in enumerate(jobs, 1):
        name = job["document_id"]
        preview = root / f"{i:02}.png"
        with pymupdf.open(verified(assets[name], cache), filetype="pdf") as pdf:
            page = pdf[job["page_number"] - 1]
            native = page.get_text("text", sort=False)
            page.get_pixmap(matrix=pymupdf.Matrix(1.6, 1.6)).save(str(preview))
        outputs = {}
        records = {}
        for profile in PROFILES:
            r = load_json(folder / profile / f"{i:02}.json")
            outputs[profile] = observe(r, native)
            # Strip timestamps and caches from the review identity.
            records[profile] = {
                k: r[k] for k in ("document", "reason", "status", "markdown") if k in r
            }
        save_json(records, root / f"{i:02}.json")
        pages.append(
            dict(
                job,
                slot=i,
                outputs=outputs,
                preview_hash=sha256(preview.read_bytes()).hexdigest(),
                records_hash=digest(records),
            )
        )
    packet = dict(
        version=VERSION,
        design=design,
        pages=pages,
        profiles={k: v["profile"] for k, v in timing.items()},
        human_reviewed=False,
        scientific_approval=False,
    )
    save_json(packet, root / "review.json")
    result = dict(
        sample_digest=SAMPLE_HASH,
        packet_hash=digest(packet),
        diagnostics={},
        human_metrics=None,
    )
    for group in ("development", "heldout", "all"):
        selected = [p for p in pages if group == "all" or p["group"] == group]
        result["diagnostics"][group] = measurements(selected, PROFILES)
    result["resources"] = {}
    for name, run in timing.items():
        stats = run["measurements"]
        result["resources"][name] = dict(
            wall_seconds=run["wall_seconds"],
            peak_process_mib=run["peak_process_mib"],
            page_seconds=sum(x["seconds"] for x in stats),
            resumed=sum(x["resumed"] for x in stats),
        )
    save_json(timing, root / "timing.json")
    return result


def private_path(root):
    root = Path(root).resolve()
    if any(
        (p / ".git").is_file() or (p / ".git" / "HEAD").exists()
        for p in (root, *root.parents)
    ):
        raise ValueError("Keep private artifacts outside Git")
    return root


def claim_store(store, action):
    """Do not share a page-selection cache between blinded and evidence jobs."""
    marker = store / "private-purpose.json"
    purpose = dict(version=VERSION, action=action)
    if store.is_symlink() or marker.is_symlink():
        raise ValueError("Unsafe conversion directory")
    if marker.exists():
        if load_json(marker) != purpose:
            raise ValueError("Use a separate private conversion store for each job")
    else:
        if store.exists() and any(store.iterdir()):
            raise ValueError("Use a dedicated empty conversion store")
        save_once(purpose, marker)


def execute(action, snapshot, cache, store, output):
    from .processing import destinations
    from codal_rag.pipelines.research import package_fingerprint

    destinations(snapshot, cache, store, output)
    private_path(store)
    private_path(output)
    if output.exists() or output.is_symlink():
        raise FileExistsError("Use a fresh output directory")
    if action not in ("quality", "crosswalk"):
        raise ValueError("Invalid document job")
    start = utc()
    seal = check_snapshot(snapshot, cache, Corpus.PAPER)
    inv = inventory(snapshot, Corpus.PAPER)
    claim_store(store, action)
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        folder = Path(tmp)
        stage = folder / "stage"
        root = stage / "private"
        root.mkdir(parents=True)
        if action == "quality":
            result = _compare(folder, root, cache, store, inv)
        else:
            from .crosswalk import diagnose

            result = diagnose(snapshot, cache, store, root, inv)
        manifest = dict(
            version=VERSION,
            action=action,
            source=seal,
            started=start,
            completed=utc(),
            code=package_fingerprint(),
            result=result,
            scoring=False,
            files={
                f.name: sha256(f.read_bytes()).hexdigest()
                for f in root.iterdir()
                if f.is_file()
            },
        )
        save_json(
            dict(manifest, manifest_hash=digest(manifest)), root / "manifest.json"
        )
        if output.exists():
            raise FileExistsError("Destination changed during processing")
        stage.rename(output)
    return result


if __name__ == "__main__":
    import sys

    folder, cache, store, name = sys.argv[1:]
    if name not in PROFILES:
        raise ValueError("Unknown converter")
    _worker(Path(folder), Path(cache), Path(store), name)
