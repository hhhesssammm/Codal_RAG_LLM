"""Content-addressed originals, append-only conversion history, explicit amendments."""

from hashlib import sha256
from pathlib import Path
from importlib.metadata import version
import os
import sqlite3
import tempfile
from uuid import uuid4

from codal_rag.documents.canonical import build
from codal_rag.storage.json_io import save_json, load_json, digest


class Markdown:
    name = "markdown-v1"

    def convert(self, path):
        return [(None, path.read_text(encoding="utf-8-sig"))]


class Docling:
    name = "docling"

    def convert_page(self, source, number, settings):
        """One original page. Never initialize the default model pipeline here."""
        from docling.document_converter import DocumentConverter, NativePdfFormatOption
        from docling.datamodel.base_models import InputFormat, ConversionStatus
        from docling.datamodel.pipeline_options import NativePdfPipelineOptions
        from docling.datamodel.base_models import DocumentStream

        if not hasattr(self, "_native") or self._options != digest(settings):
            options = NativePdfFormatOption(
                pipeline_options=NativePdfPipelineOptions(**settings)
            )
            self._native = DocumentConverter(
                allowed_formats=[InputFormat.PDF],
                format_options={InputFormat.PDF: options},
            )
            self._options = digest(settings)
        result = self._native.convert(
            DocumentStream(name="source.pdf", stream=source),
            page_range=(number, number),
        )
        if result.status != ConversionStatus.SUCCESS or set(result.document.pages) != {
            number
        }:
            raise ValueError("Docling incomplete or wrong page")
        return result.document.export_to_markdown(page_no=number)

    def convert(self, path):
        from docling.document_converter import DocumentConverter

        doc = DocumentConverter().convert(path).document
        return (
            [(p, doc.export_to_markdown(page_no=p)) for p in sorted(doc.pages)]
            if doc.pages
            else [(None, doc.export_to_markdown())]
        )


class PyMuPDF4LLM:
    name = "pymupdf4llm"

    def convert_page(self, source, number, settings):
        import pymupdf
        import pymupdf4llm

        # Only the rule-based path. The default layout engine may initialize ONNX.
        old = pymupdf4llm._use_layout
        try:
            pymupdf4llm.use_layout(False)
            with pymupdf.open(stream=source, filetype="pdf") as pdf:
                selected = [number - 1]
                headers = pymupdf4llm.IdentifyHeaders(pdf, pages=selected)
                (page,) = pymupdf4llm.to_markdown(
                    pdf,
                    pages=selected,
                    page_chunks=True,
                    hdr_info=headers,
                    show_progress=False,
                    **settings,
                )
                if page["metadata"].get("page") != number:
                    raise ValueError("PyMuPDF4LLM returned wrong page")
                return page["text"]
        finally:
            pymupdf4llm.use_layout(old)

    def convert(self, path):
        import pymupdf4llm

        return [
            (
                item.get("metadata", {}).get(
                    "page_number", item.get("metadata", {}).get("page")
                ),
                item["text"],
            )
            for item in pymupdf4llm.to_markdown(str(path), page_chunks=True)
        ]


ADAPTERS = {a.name: a for a in (Markdown, Docling, PyMuPDF4LLM)}
FIELDS = "document_id document_version company_id company symbol industry financial_year financial_period publication_date notice_id source_url split".split()


class Archive:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.root / "reports.sqlite3")
        self.db.execute("""CREATE TABLE IF NOT EXISTS reports
            (id TEXT, version TEXT, sha TEXT UNIQUE, notice TEXT UNIQUE, snapshot TEXT, original TEXT,
            active INTEGER, PRIMARY KEY(id, version))""")

    @staticmethod
    def external(metadata, pages, *, logical=None):
        """Build from a verified external source. Never insert into the Codal notice DB."""
        from .canonical import external_document

        return external_document(metadata, pages, logical=logical)

    def current(self):
        return [
            load_json(self.root / name)
            for (name,) in self.db.execute(
                "SELECT snapshot FROM reports WHERE active ORDER BY id"
            )
        ]

    def original(self, sha):
        row = self.db.execute(
            "SELECT original FROM reports WHERE sha=?", (sha,)
        ).fetchone()
        if not row:
            raise ValueError("Original missing")
        data = (self.root / row[0]).read_bytes()
        if sha256(data).hexdigest() != sha:
            raise ValueError("Original hash mismatch")
        return data

    def register(
        self, data: bytes, metadata: dict, adapter, *, supersedes=None, preview=False
    ):
        if not data or any(
            not isinstance(metadata.get(k), str) or not metadata[k].strip()
            for k in FIELDS
        ):
            raise ValueError("Complete report metadata and source bytes required")
        if metadata["split"] not in ("development", "test") or not metadata[
            "source_url"
        ].startswith(("https://", "http://")):
            raise ValueError("Invalid split or source URL")
        sha = sha256(data).hexdigest()
        meta = dict(
            metadata,
            source_hash=sha,
            document_type="annual_board_activity",
            converter=adapter.name,
            supersedes=supersedes,
        )
        key = meta["document_id"]
        original = sha + (".md" if isinstance(adapter, Markdown) else ".pdf")
        if (
            not preview
            and self.db.execute(
                "SELECT 1 FROM reports WHERE sha=? OR notice=?",
                (sha, meta["notice_id"]),
            ).fetchone()
        ):
            raise ValueError("Duplicate original or notice")
        fd, temp = tempfile.mkstemp(dir=self.root)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
            os.replace(temp, self.root / original)
            pages = adapter.convert(self.root / original)
            meta["converter_version"] = (
                version(adapter.name)
                if adapter.name in ("docling", "pymupdf4llm")
                else "1"
            )
            doc = build(meta, pages)
        except Exception as exc:
            save_json(
                dict(source_hash=sha, converter=adapter.name, error=type(exc).__name__),
                self.root / "failures" / (uuid4().hex + ".json"),
            )
            raise
        finally:
            Path(temp).unlink(missing_ok=True)
        snapshot = digest(doc) + ".json"
        save_json(doc, self.root / snapshot)
        if preview:
            return doc
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            old = self.db.execute(
                "SELECT version,snapshot FROM reports WHERE id=? AND active", (key,)
            ).fetchone()
            if (old[0] if old else None) != supersedes:
                raise ValueError("Declare the active version being superseded")
            if old:
                previous = load_json(self.root / old[1])["metadata"]
                if any(
                    meta[k] != previous[k]
                    for k in ("company_id", "financial_year", "split")
                ):
                    raise ValueError("Amendment belongs to another report")
                self.db.execute("UPDATE reports SET active=0 WHERE id=?", (key,))
            self.db.execute(
                "INSERT INTO reports VALUES (?,?,?,?,?,?,1)",
                (
                    key,
                    meta["document_version"],
                    sha,
                    meta["notice_id"],
                    snapshot,
                    original,
                ),
            )
        return doc

    def correct(self, document_id, pages, *, reviewer, reason, prior_hash):
        """Publish a reviewed Markdown revision, preserving the original and snapshots."""
        if not reviewer.strip() or not reason.strip():
            raise ValueError("Manual corrections need a reviewer and rationale")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute(
                "SELECT snapshot,sha FROM reports WHERE id=? AND active", (document_id,)
            ).fetchone()
            if not row:
                raise ValueError("Unknown report")
            old = load_json(self.root / row[0])
            self.original(row[1])
            pages = list(pages)
            if digest(old) != prior_hash or old.get("page_numbers") != [
                n for n, _ in pages
            ]:
                raise ValueError("Stale conversion or changed page mapping")
            meta = old["metadata"].copy()
            meta["corrections"] = [
                *meta.get("corrections", []),
                dict(
                    previous=prior_hash,
                    reviewer=reviewer,
                    reason=reason,
                    markdown_hash=digest(old["markdown"]),
                ),
            ]
            new = build(meta, pages)
            target = digest(new) + ".json"
            save_json(new, self.root / target)
            self.db.execute(
                "UPDATE reports SET snapshot=? WHERE id=? AND active",
                (target, document_id),
            )
        return new
