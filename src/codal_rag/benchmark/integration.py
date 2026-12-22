"""Shared dataset identity, method applicability and non-executable study plan."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from importlib.resources import files
from types import MappingProxyType

import yaml

from codal_rag.benchmark.external.registry import Corpus, FB, FL, Track
from codal_rag.experiments.registry import COMPARISONS, PRIMARY, REGISTRY, Settings
from codal_rag.storage.json_io import digest

FIXTURE_VERSION = "synthetic-markdown/1"
CODAL = "codalbench"
THESIS = "codalbench.thesis"
SHARED = Track.SHARED.value
SUPPLIED = Track.SUPPLIED.value
DERIVED = Track.DERIVED.value
ORACLE = Track.ORACLE.value
CONTEXT = "supplied-context"
EGAR = tuple(k for k in REGISTRY if k not in PRIMARY)
POOLS = (Corpus.NOTEBOOK.value, Corpus.PAPER.value)


@dataclass(frozen=True)
class Dataset:
    name: str
    language: str
    splits: tuple[str, ...]
    tracks: tuple[str, ...]
    revision: str | None


DATASETS = MappingProxyType(
    {
        CODAL: Dataset(CODAL, "fa", ("development", "test"), (THESIS, ORACLE), None),
        **{
            r.name: Dataset(
                r.name,
                r.language,
                tuple(s for s, _ in r.splits),
                tuple(t.value for t in r.tracks),
                r.revision,
            )
            for r in (FB, FL)
        },
    }
)


@dataclass(frozen=True)
class Selection:
    dataset: str
    track: str
    split: str
    corpus: str = "none"

    def __post_init__(self):
        d = DATASETS.get(self.dataset)
        if not d or self.track not in d.tracks or self.split not in d.splits:
            raise ValueError("Invalid dataset, track or split")
        if self.corpus not in (POOLS if self.dataset == FB.name else ("none",)):
            raise ValueError("Invalid corpus for this dataset")

    @property
    def language(self):
        return DATASETS[self.dataset].language


@dataclass(frozen=True)
class Question:
    original_id: int | str
    text: str
    # Only for the supplied track. Preserve company order and empty slots.
    context: tuple[tuple[str, tuple[str, ...]], ...] = ()


@dataclass(frozen=True)
class Runtime:
    selection: Selection
    revision: str
    corpus_version: str
    questions: tuple[Question, ...]
    documents: tuple[dict, ...]
    synthetic: bool = False
    members: tuple[tuple[str, str], ...] = ()

    def __post_init__(self):
        s = self.selection
        release = DATASETS[s.dataset]
        if (
            not self.synthetic
            and release.revision
            and self.revision != release.revision
        ):
            raise ValueError("Mismatched dataset revision")
        if blocked_track(s):
            raise ValueError(blocked_track(s))
        ids = [q.original_id for q in self.questions]
        if not ids or len(ids) != len(set(ids)):
            raise ValueError("Empty or duplicate runtime question IDs")
        if any(bool(q.context) != (s.track == SUPPLIED) for q in self.questions):
            raise ValueError("Supplied context outside its protocol")
        if s.track == SUPPLIED and self.documents:
            raise ValueError("No corpus in the supplied-context condition")
        seen = set()
        for d in self.documents:
            m = d["metadata"]
            if (
                m["document_id"] in seen
                or m["dataset_revision"] != self.revision
                or any(m[k] != v for k, v in asdict(s).items())
            ):
                raise ValueError("Mixed document identities or duplicate document")
            seen.add(m["document_id"])

    def question(self, original_id):
        for q in self.questions:
            if (
                type(original_id) is type(q.original_id)
                and q.original_id == original_id
            ):
                return q
        raise ValueError("Unknown ID for the requested split")

    def identity(self):
        return dict(
            **asdict(self.selection),
            revision=self.revision,
            corpus_version=self.corpus_version,
            language=self.selection.language,
            synthetic=self.synthetic,
        )


def protocol():
    return yaml.safe_load(
        files("codal_rag.benchmark")
        .joinpath("integration.yaml")
        .read_text(encoding="utf-8")
    )


def settings():
    values = protocol()["fixture"]
    cfg = Settings(**values)
    if (
        not cfg.smoke
        or not cfg.estimate_tokens
        or cfg.repeats != 1
        or cfg.verifier
        or (cfg.embedding, cfg.generator, cfg.reranker)
        != ("smoke-hash-v1", "mock-offline", "mock-lexical")
    ):
        raise ValueError("Only one offline fixture repetition is enabled")
    return cfg


def plan():
    config = protocol()
    policy = config["planning"]
    n = policy["final_repetitions"]
    counts = {FB.name: dict(FB.splits)["OPEN_SOURCE"], FL.name: dict(FL.splits)["test"]}
    matrix = {
        k: dict(
            questions=v, primary=v * n * len(PRIMARY), exploratory=v * n * len(EGAR)
        )
        for k, v in counts.items()
    }
    total = sum(x["primary"] + x["exploratory"] for x in matrix.values())
    if total != policy["final_slots"] or n != 5:
        raise ValueError("Study plan drift")
    return dict(
        version=config["version"],
        configuration_hash=digest(config),
        primary=PRIMARY,
        exploratory=EGAR,
        comparisons=COMPARISONS,
        **policy,
        registry={k: asdict(v) for k, v in DATASETS.items()},
        pools=POOLS,
        optional_tracks=dict(supplied_context=0, oracle=0, additional_corpus=0),
        datasets=matrix,
        validation_available=dict(FL.splits)["validation"],
        executable_trials=0,
        scoring=False,
        models_enabled=False,
        note="Planning slots only. Supplied context has no retrieval arms. Additional and oracle conditions are separate.",
    )


def blocked_track(s):
    return {
        Track.FULL.value: "No verified original FinLFQA filings",
        Track.RESTRICTED.value: "Separate public document grant required and execution not approved",
        ORACLE: "Private oracle diagnostics are isolated from answering",
    }.get(s.track)


def unavailable(view, name):
    """Applicability only. Real execution has a separate, closed authorization gate."""
    s = view.selection
    reason = blocked_track(s)
    if reason:
        return reason
    if s.track == SUPPLIED:
        return (
            None if name == CONTEXT else "Supplied context bypasses retrieval and EGAR"
        )
    method = REGISTRY.get(name)
    if not method:
        return "Unknown or incompatible method"
    return missing_features(view.documents, s.track, method)


def missing_features(documents, track, method):
    """The selector and the index must apply the same feature requirements."""
    if not documents:
        return "Missing structured documents"
    if method.route and any(
        not d["metadata"].get("company_id")
        or not (d["metadata"].get("company") or d["metadata"].get("symbol"))
        or not d["metadata"].get("financial_year")
        for d in documents
    ):
        return "Routing needs public company and reporting-year metadata"
    if method.metadata == "structural" or method.boundary == "structure":
        if track == DERIVED:
            return "Derived passages lack document paths and financial periods"
        if any(
            not d["metadata"].get(k)
            for d in documents
            for k in ("company", "financial_year", "financial_period")
        ):
            return "Missing public company, year or period"
        if any(
            not any(b["heading_path"] for b in d["blocks"] if b["kind"] != "heading")
            for d in documents
        ):
            return "Missing source heading paths for structural methods or the A1 comparison"
    return None


def readiness(view):
    reasons = []
    if not view.synthetic:
        reasons.append("Real model execution and scoring are disabled")
        if view.selection.dataset == FB.name:
            reasons.extend(
                [
                    "Scientific representation approval pending",
                    "Evidence coverage is incomplete",
                ]
            )
        if view.selection.split in ("test", "OPEN_SOURCE"):
            reasons.append("Evaluation split locked")
    if reason := blocked_track(view.selection):
        reasons.append(reason)
    names = (CONTEXT,) if view.selection.track == SUPPLIED else tuple(REGISTRY)
    return dict(
        **view.identity(),
        questions=len(view.questions),
        documents=len(view.documents),
        membership=len(view.members),
        restrictions=reasons,
        real_execution=False,
        scoring=False,
        methods={k: unavailable(view, k) for k in names},
    )
