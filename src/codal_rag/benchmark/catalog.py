"""Read the public snapshot tree alone. Only an explicit Codal import sees v4 annotations."""

from __future__ import annotations

from dataclasses import asdict, replace
from hashlib import sha256
import json
from pathlib import Path

from codal_rag.benchmark.external.registry import FB, FL, FL_IDS
from codal_rag.benchmark.external.sources import ordered_slots, passage_entry
from codal_rag.benchmark.integration import (
    CODAL,
    THESIS,
    DERIVED,
    SHARED,
    SUPPLIED,
    Question,
    Runtime,
    Selection,
    blocked_track,
    protocol,
)
from codal_rag.benchmark.schema import public, validate
from codal_rag.documents.canonical import build
from codal_rag.storage.json_io import digest


def _text(x):
    return type(x) is str and bool(x.strip())


def project_question(row, s):
    base = {"benchmark", "revision", "split", "original_id", "question", "track"}
    extra = {SHARED: {"corpus"}, SUPPLIED: {"stage", "context"}, DERIVED: set()}
    if s.track not in extra or set(row) != base | extra[s.track]:
        raise ValueError("Unexpected or private runtime fields")
    release = FB if s.dataset == FB.name else FL
    if (row["benchmark"], row["revision"], row["split"], row["track"]) != (
        s.dataset,
        release.revision,
        s.split,
        s.track,
    ) or not _text(row["question"]):
        raise ValueError("Mismatched public question identity")
    rid = row["original_id"]
    if s.track == SHARED:
        if not _text(rid) or row["corpus"] != s.corpus:
            raise ValueError("Wrong public pool or ID")
    elif type(rid) is not int or rid not in FL_IDS[s.split]:
        raise ValueError("Invalid or cross-split FinLFQA ID")
    context = ()
    if s.track == SUPPLIED:
        c = row["context"]
        if (
            row["stage"] != "answer"
            or type(c) is not dict
            or len(c) != 2
            or any(
                not _text(k)
                or type(v) is not list
                or not v
                or any(type(x) is not str for x in v)
                for k, v in c.items()
            )
        ):
            raise ValueError("Expected ordered answer-stage paragraphs")
        context = tuple((k, tuple(v)) for k, v in c.items())
    return Question(rid, row["question"], context)


def context_for(view, original_id):
    """Return original ordered slots, including blanks. No search or attribution join."""
    s = view.selection
    if s.track != SUPPLIED:
        raise ValueError("No supplied context on this track")
    q = view.question(original_id)
    return ordered_slots(
        q.original_id, {k: list(v) for k, v in q.context}, s.split, view.revision
    )


def _metadata(
    s,
    revision,
    key,
    version,
    source_hash,
    *,
    company=None,
    symbol=None,
    company_id=None,
    financial_year=None,
    financial_period=None,
    aliases=(),
):
    if any(not _text(v) for v in (key, version, source_hash, revision)):
        raise ValueError("Incomplete source identity")
    if any(
        v is not None and not _text(v)
        for v in (company, company_id, symbol, financial_period, financial_year)
    ):
        raise ValueError("Use literal public metadata or null")
    if not isinstance(aliases, (list, tuple)) or not all(_text(v) for v in aliases):
        raise ValueError("Invalid public company aliases")
    return dict(
        **asdict(s),
        benchmark=s.dataset,
        dataset_revision=revision,
        language=s.language,
        document_id=key,
        document_version=version,
        source_hash=source_hash,
        company=company,
        symbol=symbol,
        company_id=company_id,
        financial_year=financial_year,
        financial_period=financial_period,
        aliases=list(aliases),
    )


def passage_document(s, item, revision):
    if (
        s.track != DERIVED
        or set(item) != {"passage_id", "ticker", "text"}
        or not _text(item["ticker"])
        or not _text(item["text"])
    ):
        raise ValueError("Invalid independent passage")
    entry = passage_entry(item, s.split, revision)
    meta = _metadata(
        s,
        revision,
        entry["passage_id"],
        revision,
        sha256(item["text"].encode()).hexdigest(),
        symbol=entry["ticker"],
    )
    return dict(
        schema_version=1, metadata=meta, blocks=[entry["block"]], page_numbers=[None]
    )


def _public_file(root, rel, pins):
    path = root
    for part in rel.split("/"):
        path = path / part
        if path.is_symlink() or path.resolve().parent != path.parent.resolve():
            raise ValueError("Linked runtime artifact")
    if not path.resolve().is_relative_to(root):
        raise ValueError("Invalid runtime location")
    data = path.read_bytes()
    if sha256(data).hexdigest() != pins[rel]:
        raise ValueError("Public artifact differs from the accepted release")
    return json.loads(data)


def open_release(root, selection):
    """Read-only release inspection, including split accounting. This does not authorize runs."""
    s = selection
    if blocked_track(s) or s.dataset == CODAL:
        raise ValueError(
            blocked_track(s) or "Use the validated CodalBench snapshot adapter"
        )
    root = Path(root)
    if root.is_symlink():
        raise ValueError("Linked runtime directory")
    folder = s.corpus if s.track == SHARED else s.split
    pins = protocol()["public_sha256"]

    def read(name):
        return _public_file(root.resolve(), f"{s.track}/{folder}/{name}.json", pins)

    release = FB if s.track == SHARED else FL
    tasks = tuple(project_question(r, s) for r in read("questions"))
    if len(tasks) != dict(release.splits)[s.split]:
        raise ValueError("Incomplete question split")
    members = ()
    docs = ()
    if s.track == SHARED:
        members = tuple((m["name"], m["sha256"]) for m in read("documents"))
    elif s.track == DERIVED:
        docs = tuple(passage_document(s, p, release.revision) for p in read("passages"))
    return Runtime(
        s,
        release.revision,
        release.git_revision if members else release.revision,
        tasks,
        docs,
        members=members,
    )


PUBLIC_FIELDS = (
    "company",
    "symbol",
    "company_id",
    "financial_year",
    "financial_period",
    "aliases",
)


def markdown_document(s, revision, metadata, markdown):
    """Use the shared CDM directly. A Markdown source has no implicit PDF page."""
    if (
        s.track not in (THESIS, SHARED)
        or not _text(markdown)
        or set(metadata) - {"document_id", "document_version", *PUBLIC_FIELDS}
    ):
        raise ValueError("Only declared public Markdown inputs are allowed")
    content = sha256(markdown.encode("utf-8")).hexdigest()
    m = _metadata(
        s,
        revision,
        metadata["document_id"],
        metadata["document_version"],
        content,
        **{k: metadata[k] for k in PUBLIC_FIELDS if k in metadata},
    )
    m.update(
        converter="markdown-v1",
        converter_version="1",
        conversion_revision=digest([asdict(s), revision, content, "markdown-v1"]),
    )
    return build(m, [(None, markdown)], external=True)


def with_markdown(view, sources):
    """Attach an independent versioned representation to an entire FinanceBench pool."""
    if view.selection.track != SHARED or not view.members:
        raise ValueError("Requires a shared inventory")
    membership = dict(view.members)
    docs = []
    for source in sources:
        if set(source) != {"metadata", "markdown", "pdf_sha256"}:
            raise ValueError("Unexpected representation fields")
        doc = markdown_document(
            view.selection, view.revision, source["metadata"], source["markdown"]
        )
        meta = doc["metadata"]
        if (
            meta["document_id"] not in membership
            or membership[meta["document_id"]] != source["pdf_sha256"]
        ):
            raise ValueError("Source not in this pool")
        meta["original_sha256"] = source["pdf_sha256"]
        docs.append(doc)
    if {d["metadata"]["document_id"] for d in docs} != set(membership):
        raise ValueError("Incomplete independent pool")
    return replace(view, documents=tuple(docs))


def codal_snapshot(data, split):
    """Validate in the import layer then drop references, annotator fields and scope hints."""
    validate(data)
    s = Selection(CODAL, THESIS, split)
    tasks = tuple(
        Question(q["question_id"], q["question_text"])
        for q in (public(r) for r in data["questions"] if r["split"] == split)
    )
    docs = []
    for d in data["documents"]:
        m = d["metadata"]
        if m["split"] != split:
            continue
        meta = _metadata(
            s,
            data["dataset_version"],
            m["document_id"],
            m["document_version"],
            m["source_hash"],
            **{k: m[k] for k in PUBLIC_FIELDS if k in m},
        )
        blocks = []
        for b in d["blocks"]:
            clean = {
                k: b[k]
                for k in (
                    "block_id",
                    "kind",
                    "text",
                    "heading_path",
                    "section_id",
                    "parent_section_id",
                    "page_number",
                    "table_id",
                    "level",
                    "markdown_lines",
                )
                if k in b
            }
            if "rows" in b:
                clean["rows"] = [
                    dict(
                        row_id=r["row_id"],
                        start=r["start"],
                        end=r["end"],
                        cells=[
                            {k: c[k] for k in ("column_id", "value", "start", "end")}
                            for c in r["cells"]
                        ],
                    )
                    for r in b["rows"]
                ]
            blocks.append(clean)
        docs.append(
            dict(
                schema_version=1,
                metadata=meta,
                blocks=blocks,
                page_numbers=d["page_numbers"],
            )
        )
    return Runtime(
        s,
        data["dataset_version"],
        data["corpus_version"],
        tasks,
        tuple(docs),
        data["synthetic"],
    )
