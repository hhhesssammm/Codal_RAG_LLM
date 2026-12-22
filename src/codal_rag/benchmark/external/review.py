"""Blinded page selection, reproducible diagnostics and private visual review material."""

from __future__ import annotations

from collections import Counter
from html import escape
import re

from codal_rag.documents.audit import CONVERTERS
from codal_rag.storage.json_io import digest, save_json
from .acquisition import documents, verified
from .conversion import convert_page, pinned
from .registry import Corpus
from .sampling import preflight

SAMPLE_HASH = "75b28d244e460643fb1cd544e4e37d87b238d48acece4532c1cfadc29ec5e986"
# Literal token coverage is diagnostic only. This contains no benchmark fields.
NUMBER = re.compile(r"(?<!\w)\(?[+$€£−-]?\d[\d,]*(?:\.\d+)?%?\)?")


def observe(result, native):
    doc = result.get("document", {})
    text = doc.get("raw_pages", [dict(text=result.get("markdown", ""))])[0]["text"]
    original = Counter(NUMBER.findall(native))
    extracted = Counter(NUMBER.findall(text))
    blocks = doc.get("blocks", [])
    return dict(
        status=result["status"],
        reason=result.get("reason"),
        text_hash=digest(text),
        conversion_hash=digest(doc) if doc else None,
        characters=len(text),
        numbers_found=sum((original & extracted).values()),
        native_numbers=sum(original.values()),
        headings=sum(b["kind"] == "heading" for b in blocks),
        tables=sum(b["kind"] == "table" for b in blocks),
        review_flags=sorted({flag for b in blocks for flag in b["review_flags"]}),
    )


def measurements(pages, profiles=CONVERTERS):
    data = {}
    for name in profiles:
        outputs = [p["outputs"][name] for p in pages]
        failed = sum(o["status"] != "converted" for o in outputs)
        data[name] = dict(
            attempted=len(outputs),
            failed=failed,
            page_failure_rate=failed / len(outputs),
            pages_with_tables=sum(o["tables"] > 0 for o in outputs),
            pages_with_headings=sum(o["headings"] > 0 for o in outputs),
            **{
                k: sum(o[k] for o in outputs)
                for k in ("headings", "tables", "numbers_found", "native_numbers")
            },
        )
    return data


def paired(cache, inventory, store, private):
    import pymupdf

    engines = {name: pinned(name) for name in CONVERTERS}
    design = preflight(cache, inventory)
    if digest(design) != SAMPLE_HASH:
        raise ValueError("Sampling drift. Review the probe results before converting.")
    pages = []
    assets = documents(Corpus.PAPER)
    reference = []
    observations = {k: [] for k in CONVERTERS}
    diagnostics = []
    views = []
    for i, job in enumerate(design["pages"], 1):
        key = job["document_id"]
        n = job["page_number"]
        raw = verified(assets[key], cache).read_bytes()
        with pymupdf.open(stream=raw, filetype="pdf") as pdf:
            page = pdf[n - 1]
            native = page.get_text("text", sort=False)
            image = private / f"source-{i:02}.png"
            image.parent.mkdir(parents=True, exist_ok=True)
            page.get_pixmap(matrix=pymupdf.Matrix(1.6, 1.6)).save(str(image))
        outputs = {}
        panels = []
        reference.append(
            dict(
                job, source_location=f"{key} / PDF {n}", text="", headings={}, cells={}
            )
        )
        for name, (adapter, profile) in engines.items():
            r = convert_page(store, inventory[key], raw, n, adapter, profile)
            save_json(r, private / "conversions" / name / f"{i:02}.json")
            out = observe(r, native)
            outputs[name] = out
            receipt = r.get("receipt", r)
            diagnostics.append(
                dict(
                    page=i,
                    engine=name,
                    resumed=r.get("resumed", False),
                    seconds=receipt["seconds"],
                    status=r["status"],
                )
            )
            text = r.get("markdown", "")
            if r["status"] == "converted":
                text = r["document"]["raw_pages"][0]["text"]
                observations[name].append(
                    dict(
                        job,
                        text=text,
                        headings={},
                        cells={},
                        errors=[],
                        conversion_hash=out["conversion_hash"],
                    )
                )
            panels.append(
                f"<article><h3>{name} · {r['status']}</h3><pre>{escape(text or out['reason'] or '')}</pre></article>"
            )
        pages.append(dict(job, outputs=outputs))
        views.append(
            f'<section id="p{i}"><h2>{i:02} · {escape(key)} · PDF {n} · {job["stratum"]}</h2>'
            f'<div><a href="{image.name}"><img loading="lazy" src="{image.name}" alt="Original page {n}"></a>'
            f"{''.join(panels)}</div></section>"
        )
    packet = dict(
        version="financebench-paired/1",
        synthetic=False,
        approval="pending",
        sample_hash=SAMPLE_HASH,
        profiles={k: v[1] for k, v in engines.items()},
        human_metrics=None,
        diagnostics=measurements(pages),
        pages=pages,
    )
    save_json(packet, private / "packet.json")
    save_json(design, private / "design.json")
    save_json(diagnostics, private / "timing.json")
    save_json(
        dict(
            packet_hash=digest(packet),
            annotator="",
            reviewer="",
            annotation_version="",
            reviewed_at="",
            human_reviewed=False,
            reference=reference,
            observations=observations,
        ),
        private / "annotations.json",
    )
    links = " ".join(f'<a href="#p{i}">{i:02}</a>' for i in range(1, len(pages) + 1))
    (private / "index.html").write_text(
        HTML + f"<nav>{links}</nav>" + "".join(views), encoding="utf-8"
    )
    return dict(
        packet_hash=digest(packet),
        automatic=packet["diagnostics"],
        human_review="pending",
        resumed=sum(r["resumed"] for r in diagnostics),
    )


HTML = """<!doctype html><html lang="en"><meta charset="utf-8">
<title>FinanceBench · Paired conversion review</title>
<style>body{background:#f4f6f7;color:#152f43;font:16px/1.5 system-ui;margin:2%}
h1,h2{letter-spacing:-.03em}nav{background:#fff;padding:1em;position:sticky;top:0}
a{color:#006e71;padding:3px}section{scroll-margin:8em}div{display:grid;grid-template-columns:1.25fr 1fr 1fr;gap:12px}
article{min-width:0;background:#fff;padding:0 12px}img{width:100%}pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:85vh;overflow:auto}
@media(max-width:850px){div{display:block}nav{position:static}}</style>
<h1>FinanceBench · Conversion review</h1>
<p>Private review copy · 60 PDF pages · Human annotations pending. Open a source image for full size.
Transcribe the source independently before aligning each output in annotations.json. Report missing values, units, signs and period columns.</p>"""
