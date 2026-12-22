"""Compare aligned annotations. Empty denominators remain missing."""

from collections import Counter


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(row[j] + 1, new[-1] + 1, row[j - 1] + (x != y)))
        row = new
    return row[-1]


def audit(reference, predicted, target=60, *, quality=False):
    def index(rows):
        result = {(r["source_hash"], r["page_number"]): r for r in rows}
        if len(result) != len(rows):
            raise ValueError("Duplicate audit page")
        return result

    ref, out = index(reference), index(predicted)
    if set(out) - set(ref):
        raise ValueError("Unexpected audit page")
    n = Counter()
    correct = Counter()

    def add(metric, score, count=1):
        correct[metric] += score
        n[metric] += count

    for key, g in ref.items():
        p = out.get(key, {})
        gold, found = g["headings"], p.get("headings", {})
        common = set(gold) & set(found)
        if quality:
            add("heading_precision", len(common), len(found))
            add("heading_recall", len(common), len(gold))
            add("page_failure_rate", int(key not in out))
            for metric in (
                "value",
                "row",
                "column",
                "alignment",
                "negative",
                "negative_preservation",
                "unit",
                "scale",
                "period",
                "source_location",
            ):
                add(metric, 0, 0)
        add("heading_f1", 2 * len(common), len(gold) + len(found))
        add(
            "heading_level_accuracy",
            sum(gold[k] == found[k] for k in common),
            len(common),
        )
        add("cer", distance(g["text"], p.get("text", "")), len(g["text"]))
        for cid, cell in g["cells"].items():
            candidate = p.get("cells", {}).get(cid, {})
            if quality and cell.get("negative") is True:
                add("negative_preservation", candidate.get("negative") is True)
            if quality and cell.get("scale") is not None:
                add("scale", candidate.get("scale") == cell["scale"])
            for field in (
                "value",
                "row",
                "column",
                "unit",
                "negative",
                "period",
                "source_location",
            ):
                if cell.get(field) is not None:
                    add(field, candidate.get(field) == cell[field])
            if all(cell.get(k) is not None for k in ("row", "column")):
                add(
                    "alignment",
                    all(candidate.get(k) == cell[k] for k in ("row", "column")),
                )
    return dict(
        target=target,
        pages=len(ref),
        missing=len(set(ref) - set(out)),
        strata=dict(Counter(r["stratum"] for r in reference)),
        metrics={
            k: dict(value=correct[k] / v if v else None, n=v) for k, v in n.items()
        },
    )


CONVERTERS = ("docling", "pymupdf4llm")
STRATA = {"text", "table", "scanned"}
ERRORS = (
    "rtl",
    "zwnj",
    "digits",
    "negative_sign",
    "merged_cells",
    "header_repetition",
    "unit_inheritance",
    "period_alignment",
    "page_provenance",
)
TARGET = 60


def _index(rows, *, reference=False, strata=STRATA):
    result = {}
    for page in rows:
        number = page["page_number"]
        key = (page["source_hash"], number)
        if type(number) is not int or number < 1 or key in result:
            raise ValueError("Invalid or duplicate page mapping")
        if (
            not isinstance(page["text"], str)
            or not isinstance(page["headings"], dict)
            or not isinstance(page["cells"], dict)
        ):
            raise ValueError("Invalid page content")
        if reference:
            if (
                page["stratum"] not in strata
                or not page.get("source_location")
                or not page["text"].strip()
            ):
                raise ValueError("Invalid annotated page, location or stratum")
            if page["stratum"] == "table" and not page["cells"]:
                raise ValueError("Table reference requires cells")
            for title, level in page["headings"].items():
                if not title.strip() or type(level) is not int or level <= 0:
                    raise ValueError("Missing heading text or level")
            for cell in page["cells"].values():
                if (
                    any(
                        cell.get(k) in (None, "")
                        for k in ("value", "row", "column", "source_location")
                    )
                    or not {"period", "unit", "negative"} <= cell.keys()
                ):
                    raise ValueError("Incomplete human cell coordinates")
        else:
            if not isinstance(page.get("errors"), list) or set(page["errors"]) - set(
                ERRORS
            ):
                raise ValueError("Record reviewed page error categories")
        result[key] = page
    return result


def _controlled(documents):
    from codal_rag.storage.json_io import digest

    result = {}
    for d in documents:
        m = d["metadata"]
        sha = m["source_hash"]
        if sha in result:
            raise ValueError("Duplicate original in conversion inventory")
        result[sha] = dict(
            document_id=m["document_id"],
            document_version=m["document_version"],
            converter=m.get("converter"),
            version=m.get("converter_version"),
            markdown_hash=digest(d["markdown"]),
            blocks_hash=digest(d["blocks"]),
            pages=d.get("page_numbers", []),
            history=m.get("corrections", []),
        )
    return result


def conversion_report(reference, converters, documents, decision):
    """Recomputable paired evidence. Explicit reviewer observations, no score cutoff."""
    from codal_rag.storage.json_io import digest

    if (
        set(converters) != set(CONVERTERS)
        or not reference["annotation_version"]
        or not reference["annotator"]
    ):
        raise ValueError("Both converters and a versioned annotation required")
    if type(reference["synthetic"]) is not bool:
        raise ValueError("Declare source provenance")
    inventory = _controlled(documents)
    ref = _index(reference["pages"], reference=True)
    if len(ref) != TARGET:
        raise ValueError("Exactly 60 distinct annotated pages required")
    for sha, page in ref:
        if sha not in inventory or page not in inventory[sha]["pages"]:
            raise ValueError("Original hash or page mapping differs")
    strata = Counter(r["stratum"] for r in ref.values())
    absent = reference["absent_strata"]
    if set(absent) != STRATA - strata.keys() or not all(
        isinstance(v, str) and v.strip() for v in absent.values()
    ):
        raise ValueError("Explain absent strata")
    scores = {}
    complete = True
    for name in CONVERTERS:
        system = converters[name]
        if not isinstance(system["version"], str) or not system["version"].strip():
            raise ValueError("Missing converter version")
        pages = _index(system["pages"])
        if set(pages) - set(ref):
            raise ValueError("Converter page outside selected sample")
        missing = sorted(set(ref) - set(pages))
        complete &= not missing
        for key, p in pages.items():
            if p.get("stratum", ref[key]["stratum"]) != ref[key]["stratum"]:
                raise ValueError("Page classification mismatch")
        scores[name] = dict(
            version=system["version"],
            missing_pages=[list(x) for x in missing],
            errors={k: sum(k in p["errors"] for p in pages.values()) for k in ERRORS},
            **audit(reference["pages"], system["pages"]),
        )
    if decision.get("status") not in {"pending", "approved", "rejected"}:
        raise ValueError("Invalid review status")
    if decision["status"] != "pending" and not all(
        isinstance(decision.get(k), str) and decision[k].strip()
        for k in ("reviewer", "reason")
    ):
        raise ValueError("Reviewer and decision rationale required")
    if decision["status"] == "approved":
        selected = decision["selected"]
        if (
            not complete
            or selected not in CONVERTERS
            or not reference.get("human_reviewed") is True
        ):
            raise ValueError("Cannot approve incomplete audit")
        exceptions = decision.get("exceptions", {})
        deviating = {sha for sha, d in inventory.items() if d["converter"] != selected}
        if set(exceptions) != deviating:
            raise ValueError("Unregistered converter exception")
        for sha, item in inventory.items():
            name = item["converter"]
            if name not in converters or item["version"] != converters[name]["version"]:
                raise ValueError("Controlled converter version mismatch")
            if sha in deviating and not all(
                exceptions[sha].get(k) for k in ("reason", "approved_by")
            ):
                raise ValueError("Unapproved exception")
    body = dict(
        version="conversion/2",
        reference=reference,
        converters=converters,
        reference_hash=digest(reference),
        inventory=inventory,
        selection=[list(k) for k in sorted(ref)],
        strata=dict(strata),
        decision=decision,
        scores=scores,
        complete=complete,
    )
    return dict(body, report_hash=digest(body))


def verify_report(report, documents):
    from codal_rag.storage.json_io import digest

    if report["reference"]["synthetic"] or report["decision"]["status"] != "approved":
        raise ValueError(
            "Official study requires approved non-synthetic conversion evidence"
        )
    expected = conversion_report(
        report["reference"], report["converters"], documents, report["decision"]
    )
    if digest(expected) != digest(report):
        raise ValueError("Conversion report, original or controlled Markdown changed")
    return report["report_hash"]


def external_audit(packet, annotations, *, expected_hash):
    """Human-aligned external measurements only. No path to Codal approval."""
    from codal_rag.storage.json_io import digest

    if (
        digest(packet) != expected_hash
        or annotations.get("packet_hash") != expected_hash
        or packet.get("version") != "financebench-paired/1"
    ):
        raise ValueError("Different conversion packet")
    if annotations.get("human_reviewed") is not True or not all(
        isinstance(annotations.get(k), str) and annotations[k].strip()
        for k in ("annotator", "reviewer", "annotation_version", "reviewed_at")
    ):
        raise ValueError("Complete review provenance required")
    if annotations["annotator"].strip() == annotations["reviewer"].strip():
        raise ValueError("Independent review required")
    if packet.get("synthetic") is not False:
        raise ValueError("Use audit() separately for synthetic pages")
    pages = packet["pages"]
    ids = {(p["source_hash"], p["page_number"]): p for p in pages}
    if len(pages) != TARGET or len(ids) != TARGET:
        raise ValueError("Invalid paired sample")
    reference = annotations["reference"]

    def aligned(rows, keys):
        actual = {(p["source_hash"], p["page_number"]) for p in rows}
        if len(actual) != len(rows) or actual != keys:
            raise ValueError("Different annotation page selection")
        for p in rows:
            sample = ids[p["source_hash"], p["page_number"]]
            if p["stratum"] != sample["stratum"]:
                raise ValueError("Stratum changed")

    aligned(reference, set(ids))
    # Reuse reference shape checks, with a distinct external layout stratum.
    validated = []
    for page in reference:
        # Sampling strata are layout proxies. A reviewer can document a false positive
        # without inventing cell coordinates or changing the frozen sample.
        if (
            page["stratum"] == "table"
            and not page["cells"]
            and isinstance(page.get("no_table_reason"), str)
            and page["no_table_reason"].strip()
        ):
            validated.append(dict(page, stratum="text"))
        else:
            validated.append(page)
    _index(validated, reference=True, strata=STRATA | {"complex"})
    scores = {}
    for name in CONVERTERS:
        outputs = annotations["observations"][name]
        succeeded = {
            k for k, p in ids.items() if p["outputs"][name]["status"] == "converted"
        }
        aligned(outputs, succeeded)
        _index(outputs)
        for p in outputs:
            target = ids[p["source_hash"], p["page_number"]]["outputs"][name]
            if (
                p.get("conversion_hash") != target["conversion_hash"]
                or digest(p["text"]) != target["text_hash"]
            ):
                raise ValueError("Observation no longer matches raw converter text")
        values = audit(reference, outputs)
        values["metrics"]["page_failure_rate"] = dict(
            value=(TARGET - len(outputs)) / TARGET, n=TARGET
        )
        scores[name] = values
    return dict(
        version="external-human-review/1",
        packet_hash=expected_hash,
        annotation_hash=digest(annotations),
        scores=scores,
        approval="pending",
    )
