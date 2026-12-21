"""Answer-blind, bounded layout preflight. No converter outputs or question IDs."""

from collections import Counter
import re
from codal_rag.storage.json_io import digest
from .acquisition import documents, verified
from .registry import Corpus

DESIGN = "fb-layout/1"
QUOTAS = {"scanned": 6, "complex": 14, "table": 20, "text": 20}


def probes(sha, count):
    # At most two probes per document. No corpus-wide text pass.
    return sorted(range(1, count + 1), key=lambda p: digest([DESIGN, sha, p]))[:2]


def classify(page):
    words = page.get_text("words")
    chars = sum(len(w[4]) for w in words)
    area = page.rect.get_area()
    image = (
        max(
            (
                (page.rect & type(page.rect)(im["bbox"])).get_area()
                for im in page.get_image_info()
            ),
            default=0,
        )
        / area
    )
    # Deliberately proxies. A large bitmap may also be a photograph.
    if chars < 60 and image >= 0.45:
        return "scanned"
    if chars < 250:
        return None
    numbers = Counter(round(w[1] / 4) for w in words if re.search(r"\d", w[4]))
    if sum(n >= 3 for n in numbers.values()) >= 4:
        return "table"
    left = {round(w[1] / 8) for w in words if w[2] < page.rect.width * 0.43}
    right = {round(w[1] / 8) for w in words if w[0] > page.rect.width * 0.57}
    middle = {round(w[1] / 8) for w in words if w[0] < page.rect.width * 0.5 < w[2]}
    if len((left & right) - middle) >= 10 or image >= 0.2:
        return "complex"
    return "text" if chars >= 1000 else None


def select(candidates):
    ordered = sorted(
        candidates, key=lambda x: digest([DESIGN, x["source_hash"], x["page_number"]])
    )
    chosen = {}
    for kind, quota in [*QUOTAS.items(), (None, 60)]:
        for item in ordered:
            if len(chosen) == 60 or not quota:
                break
            if (kind and item["stratum"] != kind) or item["source_hash"] in chosen:
                continue
            chosen[item["source_hash"]] = item
            quota -= 1
    if len(chosen) != 60:
        raise ValueError("Insufficient independent source documents")
    return list(chosen.values())


def preflight(cache, inventory):
    import pymupdf

    candidates = []
    failures = []
    scanned = 0
    for name, asset in documents(Corpus.PAPER).items():
        meta = inventory[name]
        with pymupdf.open(verified(asset, cache), filetype="pdf") as pdf:
            if len(pdf) != meta["page_count"]:
                raise ValueError("Pinned page count mismatch")
            for n in probes(asset.sha256, len(pdf)):
                scanned += 1
                try:
                    kind = classify(pdf[n - 1])
                except Exception as exc:
                    failures.append([name, n, type(exc).__name__])
                    continue
                if kind:
                    candidates.append(
                        dict(
                            document_id=name,
                            source_hash=asset.sha256,
                            page_number=n,
                            stratum=kind,
                        )
                    )
    return dict(
        design=DESIGN,
        inspected=scanned,
        failures=failures,
        candidates=dict(Counter(i["stratum"] for i in candidates)),
        pages=select(candidates),
    )
