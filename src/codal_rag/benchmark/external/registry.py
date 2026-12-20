"""Reviewable dataset identities, source permissions and Phase 1 capability limits."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Literal

VERSION = "external-data/1.0"
Benchmark = Literal["financebench", "finlfqa"]
RecordID = str | int


class Track(str, Enum):
    SHARED = "financebench.shared"
    RESTRICTED = "financebench.document-restricted"
    SUPPLIED = "finlfqa.supplied-context"
    FULL = "finlfqa.full-documents"
    DERIVED = "finlfqa.derived-passages"
    ORACLE = "diagnostic.oracle"


class Corpus(str, Enum):
    NONE = "none"
    NOTEBOOK = "notebook84"
    PAPER = "metadata360"


class Issue(str, Enum):
    DOCUMENT = "missing_original_document"
    INVALID = "invalid_evidence"
    RANGE = "out_of_range"
    NULL = "null_attribution"
    EMPTY = "empty_reference_list"
    NUMBERS = "empty_numerical_references"
    DUPLICATE = "duplicate_id"
    CONFLICT = "conflicting_metadata"
    UNSUPPORTED = "unsupported_annotation"
    MISSING = "missing_reference"
    QUESTION = "invalid_question_or_id"
    CONTEXT = "invalid_supplied_context"
    KNOWLEDGE = "knowledge_string_mismatch"
    INFERENCE = "unresolved_clause_inference"
    BLANK = "blank_paragraph_slot"


class MappingStatus(str, Enum):
    UNAVAILABLE = "unavailable"
    INVALID = "invalid"
    PARTIAL = "partial"
    PARAGRAPH = "supplied_paragraph"
    PAGE = "page_only"


@dataclass(frozen=True)
class Release:
    name: Benchmark
    github: str
    git_revision: str
    dataset: str
    revision: str
    splits: tuple[tuple[str, int], ...]
    language: str
    answer_format: str
    annotations: str
    license: str
    attribution: str
    tracks: tuple[Track, ...]
    code_rights: str = (
        "No standalone license found at pinned revision. Review before reuse."
    )
    filing_rights: str = "Third-party rights unresolved. Do not redistribute filings."


FB = Release(
    "financebench",
    "patronus-ai/financebench",
    "cc39aeb4afdf33909ee1412188bf89035950c2eb",
    "PatronusAI/financebench",
    "e04404e3a97f69f79c14d42f24981a1c9c3bcd18",
    (("OPEN_SOURCE", 150),),
    "en",
    "reference text and optional rationale",
    "Author-annotated public questions and zero-based page evidence",
    "CC BY-NC 4.0",
    "Islam et al. (2023), FinanceBench, arXiv:2311.11944. Credit creators, link the source and https://creativecommons.org/licenses/by-nc/4.0/, identify changes, noncommercial use only.",
    (Track.SHARED, Track.RESTRICTED, Track.ORACLE),
)
FL = Release(
    "finlfqa",
    "yitaoLong/FinLFQA",
    "df46eff0d5cf4247acb9485fe9754bf2d288a168",
    "Dragongon/FinLFQA",
    "22900e97366d0b977b6f37863486bc9828e5bdc0",
    (("validation", 302), ("test", 706)),
    "en",
    "long-form answer with ordered attributed clauses",
    "Expert clauses, ticker paragraph positions, numerical, code and knowledge annotations",
    "MIT",
    "Long et al. (2025), FinLFQA, doi:10.18653/v1/2025.findings-emnlp.908. Preserve copyright and permission notices. Confirm applicable notices before redistribution.",
    (Track.SUPPLIED, Track.FULL, Track.DERIVED, Track.ORACLE),
)
# Original IDs are global across the pinned HF files. These are membership
# constraints, never offsets into a split or a subset.
FL_IDS = MappingProxyType({"validation": range(302), "test": range(302, 1008)})
REGISTRY = MappingProxyType({r.name: r for r in (FB, FL)})
LIMITS = MappingProxyType(
    {
        "upstream_defect": "FinLFQA get_ground_truth uses IDs as list offsets. Join on split and original ID instead.",
        "planned_correction": "finlfqa-id-aligned/1 (Phase 4, pending review, no upstream parity claim)",
        "scoring_enabled": False,
        "offline_metrics_only": "Eligibility flags describe data inputs, not computed scores.",
        "disabled_metrics": [
            "generated_code_execution_success",
            "generated_code_recall",
        ],
        "additional_planned_text_metrics": ["rouge1", "rouge2", "rougeLsum"],
        "finlfqa_score_alignment": "Original dataset ID within an explicit split. No positional lookup.",
        "oracle_runtime_enabled": False,
        "code_execution_enabled": False,
        "verified_original_finlfqa_filings": 0,
        "financebench_source_span_mapping": "pending Phase 2",
    }
)


@dataclass(frozen=True)
class Identity:
    benchmark: Benchmark
    revision: str
    split: str
    original_id: RecordID


@dataclass(frozen=True)
class Integrity:
    imported: bool
    structurally_valid: bool
    document_available: bool
    supplied_context_available: bool
    mapping: MappingStatus
    evidence_mappable: bool
    eligible_metrics: tuple[str, ...]
    fully_evaluable: bool
    flags: tuple[Issue, ...]


@dataclass(frozen=True)
class Document:
    name: str
    companies: tuple[str, ...]
    periods: tuple[int, ...]
    selected: bool
    available: bool
    flags: tuple[Issue, ...]
    sha256: str | None
    page_count: int | None
    metadata_rows: tuple[dict, ...]


@dataclass(frozen=True)
class EvaluationRecord:
    """Private only. Exact source bytes remain in the pinned cache."""

    key: Identity
    companies: tuple[str, ...]
    periods: tuple[int, ...]
    source_documents: tuple[str, ...]
    raw: dict
    integrity: Integrity
    resolving_references: int
    context: tuple[tuple[str, tuple[str, ...]], ...] = ()
    clauses: tuple[dict, ...] = ()
    # Original page index with its source. No canonical positions in Phase 1.
    pages_zero_based: tuple[tuple[str, int], ...] = ()


def applicable(record: EvaluationRecord, track: Track) -> tuple[str, ...]:
    """Data prerequisites only. Does not grant permission to score."""
    if track not in REGISTRY[record.key.benchmark].tracks:
        raise ValueError("Incompatible benchmark and track")
    if track in (Track.FULL, Track.ORACLE):
        return ()
    if track == Track.DERIVED:
        # Passage retrieval is a new task. Official attribution coordinates are local.
        return tuple(
            m
            for m in record.integrity.eligible_metrics
            if m in ("answer_text", "numerical_values")
        )
    return record.integrity.eligible_metrics
