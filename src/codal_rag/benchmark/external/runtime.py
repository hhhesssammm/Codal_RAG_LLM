"""Allowlist answering inputs. Never serialize a private record to a runtime path."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Literal
from codal_rag.storage.json_io import digest

from .registry import Corpus, EvaluationRecord, FB, FL, Identity, Issue, Track, REGISTRY


@dataclass(frozen=True)
class PublicScope:
    """A trusted caller must supply the public grant separately for exactly this task."""

    task: Identity
    corpus: Corpus
    document: str
    authority: Literal["public_condition", "explicit_user_input"]


def project(
    row: EvaluationRecord,
    track: Track,
    *,
    corpus: Corpus = Corpus.NONE,
    scope: PublicScope | None = None,
    stage: str = "answer",
) -> dict:
    key = row.key
    spec = REGISTRY[key.benchmark]
    if (
        not isinstance(track, Track)
        or track not in spec.tracks
        or key.revision != spec.revision
    ):
        raise ValueError("Invalid benchmark, revision or track")
    if track in (Track.FULL, Track.ORACLE):
        raise ValueError("Unavailable or privileged diagnostic track")
    if {Issue.DUPLICATE, Issue.QUESTION, Issue.CONTEXT}.intersection(
        row.integrity.flags
    ):
        raise ValueError("Unusable runtime identity or context")
    if stage != "answer" and (
        track is not Track.SUPPLIED or stage not in ("attribution", "iterative")
    ):
        raise ValueError("Invalid stage")
    if scope is not None and track is not Track.RESTRICTED:
        raise ValueError("A document grant is restricted to the declared condition")
    question = row.raw["question"]
    if type(question) is not str:
        raise ValueError("Invalid question")
    public = dict(
        benchmark=spec.name,
        revision=spec.revision,
        split=key.split,
        original_id=key.original_id,
        question=question,
        track=track.value,
    )
    if spec == FB:
        if not isinstance(corpus, Corpus) or corpus is Corpus.NONE:
            raise ValueError("Specify a FinanceBench corpus")
        public["corpus"] = corpus.value
        if track is Track.RESTRICTED:
            from .acquisition import documents

            if (
                not isinstance(scope, PublicScope)
                or scope.task != key
                or scope.corpus is not corpus
                or scope.authority not in ("public_condition", "explicit_user_input")
                or scope.document not in documents(corpus)
            ):
                raise ValueError("Separate public scope required")
            public["document"] = scope.document
    elif corpus is not Corpus.NONE:
        raise ValueError("Unexpected FinanceBench corpus")
    elif track is Track.SUPPLIED:
        # Preserve company order, within-company positions and blank slots.
        public["context"] = {ticker: list(texts) for ticker, texts in row.context}
        public["stage"] = stage
        if stage in ("attribution", "iterative"):
            candidates = row.raw.get("professional knowledge list")
            if not isinstance(candidates, list) or not all(
                type(v) is str for v in candidates
            ):
                raise ValueError("Invalid candidate list")
            public["knowledge_candidates"] = list(candidates)
    return public


def passage_pool(rows: Iterable[EvaluationRecord], split: str) -> list[dict]:
    """A derived, split-scoped corpus. No reverse mapping from a task to its passages."""
    pool = {}
    for row in rows:
        if (row.key.benchmark, row.key.revision, row.key.split) != (
            FL.name,
            FL.revision,
            split,
        ):
            raise ValueError("Cannot mix passage sources or splits")
        for ticker, paragraphs in row.context:
            for text in paragraphs:
                if text.strip():
                    pid = digest(
                        [Track.DERIVED.value, FL.revision, split, ticker, text]
                    )
                    pool[pid] = dict(passage_id=pid, ticker=ticker, text=text)
    return [pool[k] for k in sorted(pool)]
