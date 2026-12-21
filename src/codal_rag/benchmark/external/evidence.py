"""Evaluation-only joins. Raw PDFs and private line witnesses stay outside runtime."""

from collections import Counter, defaultdict
from codal_rag.documents.locations import STATUSES, locate, native_page, page_number
from codal_rag.storage.json_io import digest, load_json, save_json
from .acquisition import documents, verified
from .registry import Corpus


def mapping_report(root, cache, inventory, private):
    import pymupdf

    references = load_json(root / "private/financebench.json")
    grouped = defaultdict(list)
    for r in references:
        for i, ev in enumerate(r["raw"]["evidence"]):
            grouped[ev["doc_name"]].append((r["key"], i, ev))
    results = []
    assets = documents(Corpus.PAPER)
    sources = set()
    for name, rows in grouped.items():
        meta = inventory[name]
        witnesses = {}
        with pymupdf.open(verified(assets[name], cache), filetype="pdf") as pdf:
            if len(pdf) != meta["page_count"]:
                raise ValueError("PDF page count changed")
            for key, ordinal, ev in rows:
                zero = ev["evidence_page_num"]
                ref = dict(
                    key=key,
                    evidence_index=ordinal,
                    document_id=name,
                    document_version=meta["document_version"],
                    source_hash=meta["source_hash"],
                    original_index=zero,
                    quote_hash=digest(ev["evidence_text"]),
                )
                try:
                    page = page_number(zero, len(pdf))
                except ValueError:
                    results.append(
                        dict(
                            ref,
                            status="unresolved",
                            reason="invalid original page",
                            spans=[],
                        )
                    )
                    continue
                ref["page_number"] = page
                if page not in witnesses:
                    try:
                        witnesses[page] = native_page(meta, pdf[page - 1])
                    except (RuntimeError, ValueError, OSError) as exc:
                        results.append(
                            dict(
                                ref,
                                status="page_only",
                                reason="source extraction " + type(exc).__name__,
                                spans=[],
                            )
                        )
                        continue
                    witness = witnesses[page]
                    save_json(
                        witness, private / "source-pages" / (digest(witness) + ".json")
                    )
                    sources.add(digest(witness))
                witness = witnesses[page]
                results.append(
                    dict(
                        ref,
                        witness=digest(witness),
                        conversion_revision=witness["metadata"]["conversion_revision"],
                        **locate(witness, zero, ev["evidence_text"]),
                    )
                )
    if len(references) != 150 or len(results) != 189:
        raise ValueError("Unexpected pinned FinanceBench evidence count")
    counts = Counter(r["status"] for r in results)
    complete = defaultdict(list)
    for r in results:
        complete[r["key"]["original_id"]].append(
            r["status"] in ("exact", "verified_structural")
        )
    summary = dict(
        version="native-locations/1",
        questions=len(complete),
        references=len(results),
        pages=len(sources),
        documents=len(grouped),
        zero_indices=sum(r["original_index"] == 0 for r in results),
        all_references_located=sum(all(v) for v in complete.values()),
        status={s: counts[s] for s in STATUSES},
        reason=dict(Counter(r["reason"] for r in results)),
        evidence_digest=digest(results),
        approved_for_scoring=False,
    )
    save_json(
        dict(summary=summary, records=results), private / "financebench-mapping.json"
    )
    return summary
