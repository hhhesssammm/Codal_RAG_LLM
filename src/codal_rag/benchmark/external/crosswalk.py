"""Evaluation-only, lossless native-line to converted-CDM alignment. Never exported to runtime."""

from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
from codal_rag.documents.canonical import resolve, span
from codal_rag.storage.json_io import digest, load_json, save_json
from .conversion import convert_page, pinned
from .acquisition import documents, verified
from .evidence import mapping_report
from .registry import Corpus
from .review import NUMBER

VERSION = "source-crosswalk/1.2"
BASELINE = "b76c5d9c36c5dce38d38d162d32478281cc02817652a1148001fb258a17d7183"
COMPLETE = {"verified_structural", "exact"}


def line_index(native, converted):
    a, b = native["metadata"], converted["metadata"]
    if (
        any(
            a[k] != b[k]
            for k in (
                "benchmark",
                "dataset_revision",
                "corpus",
                "document_id",
                "document_version",
                "source_hash",
            )
        )
        or native["page_numbers"] != converted["page_numbers"]
    ):
        raise ValueError("Mismatched PDF identity, corpus or revision")
    if a["converter"] != "pymupdf-native-lines" or b["converter"] != "geometry":
        raise ValueError("Unexpected coordinate spaces")
    source = {block["block_id"]: block for block in native["blocks"]}
    index = {}
    for block in converted["blocks"]:
        for line in block.get("source_lines", []):
            origin = line["origin"]
            if origin not in source or origin in index:
                raise ValueError("Unbound or duplicate physical line")
            raw = source[origin]
            if (
                raw["bbox"] != line["bbox"]
                or raw["page_number"] != block["page_number"]
            ):
                raise ValueError("Changed PDF location")
            x, y = line["start"], line["end"]
            i, j = line["block_start"], line["block_end"]
            if not (
                0 <= i < j <= len(block["text"]) and 0 <= x < y <= len(raw["text"])
            ) or (
                raw["text"][x:y] != block["text"][i:j]
                or raw["text"].strip() != raw["text"][x:y]
            ):
                raise ValueError("Changed line text or offsets")
            if block["kind"] == "table":
                cell = span(
                    converted, block, row_id=line["row_id"], column_id=line["column_id"]
                )
                if not cell["start"] <= i < j <= cell["end"]:
                    raise ValueError("Changed cell identity")
            index[origin] = (block, line)
    if set(index) != set(source):
        raise ValueError("Missing or repeated source lines")
    return index


def transfer(row, native, converted, index):
    """No text re-search. Only unique native spans qualify for the position join."""
    if row["status"] not in COMPLETE:
        return dict(status="not_complete", reason=row["status"], links=[])
    if (
        row["witness"] != digest(native)
        or row["conversion_revision"] != native["metadata"]["conversion_revision"]
        or row["original_index"] + 1 != row["page_number"]
        or native["page_numbers"] != [row["page_number"]]
        or any(
            row[k] != native["metadata"][k]
            for k in ("document_id", "document_version", "source_hash")
        )
    ):
        raise ValueError("Wrong native reference")
    if not row["spans"]:
        raise ValueError("Missing native spans")
    links = []
    for s in row["spans"]:
        resolve(native, s)
        block, p = index[s["block_id"]]
        if not p["start"] <= s["start"] < s["end"] <= p["end"]:
            return dict(status="unmapped", reason="outside emitted interval", links=[])
        offset = p["block_start"] - p["start"]
        target = span(converted, block, s["start"] + offset, s["end"] + offset)
        cell = None
        if block["kind"] == "table":
            whole = span(converted, block, row_id=p["row_id"], column_id=p["column_id"])
            cell = dict(
                row_id=whole["row_id"],
                column_id=whole["column_id"],
                start=whole["start"],
                end=whole["end"],
            )
            if (whole["start"], whole["end"]) == (target["start"], target["end"]):
                target = whole
        resolve(converted, target)
        if target["text"] != s["text"]:
            raise ValueError("Non-literal crosswalk")
        links.append(
            dict(native=s, canonical=target, bbox=p["bbox"], enclosing_cell=cell)
        )
    return dict(
        status="complete_position", links=links, reason="exact character round trip"
    )


def gap_reason(quote, native):
    """Investigative flags only. Changing these diagnostics cannot affect eligibility."""
    original = " ".join(quote.split())
    body = " ".join(native["markdown"].split())
    if not body:
        return "no_native_text"
    if Counter(NUMBER.findall(original)) - Counter(NUMBER.findall(body)):
        return "numeric_tokens_not_all_present"
    if Counter(original.split()) - Counter(body.split()):
        return "other_token_or_format_difference"
    return "tokens_present_check_order_or_discontinuity"


def diagnose(snapshot, cache, store, root, inventory):
    # Private, segregated diagnostics. Existing original mappings and caches remain untouched.
    summary = mapping_report(snapshot, cache, inventory, root)
    if summary["evidence_digest"] != BASELINE:
        raise ValueError("Native alignment drift. Require a reviewed new baseline.")
    rows = load_json(root / "financebench-mapping.json")["records"]
    originals = {
        r["key"]["original_id"]: r["raw"]["evidence"]
        for r in load_json(snapshot / "private/financebench.json")
    }
    adapter, profile = pinned("geometry")
    assets = documents(Corpus.PAPER)
    groups = defaultdict(list)
    for row in rows:
        groups[row["document_id"], row["page_number"]].append(row)
    if len(groups) != 168 or len(rows) != 189 or len(originals) != 150:
        raise ValueError("Outside approved diagnostic boundary")
    refs = []
    failures = []
    complete = defaultdict(list)
    reasons = Counter()
    reused = 0
    for (name, page), items in groups.items():
        native = load_json(root / "source-pages" / (items[0]["witness"] + ".json"))
        source = verified(assets[name], cache).read_bytes()
        if sha256(source).hexdigest() != native["metadata"]["source_hash"]:
            raise ValueError("Wrong original bytes")
        candidate = convert_page(store, inventory[name], source, page, adapter, profile)
        reused += int(candidate.get("resumed", False))
        doc = candidate.get("document")
        coordinate_error = None
        if doc:
            try:
                index = line_index(native, doc)
            except ValueError as exc:
                coordinate_error = str(exc)
            save_json(doc, root / "canonical" / (digest(doc) + ".json"))
        else:
            coordinate_error = candidate["reason"]
        if coordinate_error:
            failures.append(dict(document=name, page=page, reason=coordinate_error))
        for row in items:
            key = row["key"]["original_id"]
            quote = originals[key][row["evidence_index"]]["evidence_text"]
            if digest(quote) != row["quote_hash"] or digest(native) != row["witness"]:
                raise ValueError("Original evidence changed")
            if row["status"] not in COMPLETE:
                reason = gap_reason(quote, native)
                reasons[reason] += 1
                match = dict(status="not_complete", reason=reason, links=[])
            elif coordinate_error:
                match = dict(status="unmapped", reason=coordinate_error, links=[])
            else:
                match = transfer(row, native, doc, index)
                if match["links"] and " ".join(quote.split()) != " ".join(
                    " ".join(x["canonical"]["text"].split()) for x in match["links"]
                ):
                    raise ValueError("Changed evidence content")
            complete[key].append(match["status"] == "complete_position")
            refs.append(
                dict(
                    version=VERSION,
                    native_status=row["status"],
                    **{
                        k: row[k]
                        for k in (
                            "key",
                            "document_id",
                            "document_version",
                            "source_hash",
                            "original_index",
                            "page_number",
                            "evidence_index",
                            "quote_hash",
                            "witness",
                            "conversion_revision",
                        )
                    },
                    canonical_digest=digest(doc) if doc else None,
                    canonical_revision=doc["metadata"]["conversion_revision"]
                    if doc
                    else None,
                    **match,
                )
            )
    report = dict(
        version=VERSION,
        native=summary,
        profile=profile,
        private_pages=len(groups),
        failures=failures,
        references=dict(Counter(r["status"] for r in refs)),
        reasons=dict(reasons),
        questions=dict(
            all=sum(all(v) for v in complete.values()),
            some=sum(any(v) and not all(v) for v in complete.values()),
            none=sum(not any(v) for v in complete.values()),
        ),
        position_pairs=sum(len(r["links"]) for r in refs),
        in_cells=sum(bool(l["enclosing_cell"]) for r in refs for l in r["links"]),
        crosswalk_hash=digest(refs),
        resumed=reused,
        approved_for_scoring=False,
    )
    save_json(dict(report=report, records=refs), root / "crosswalk.json")
    return report
