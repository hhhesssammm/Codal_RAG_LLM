"""Private FinLFQA contract for the planned Phase 4 correction. No evaluator."""

from __future__ import annotations
from dataclasses import dataclass
from typing import Iterable

from .registry import EvaluationRecord, FL, FL_IDS, Identity


@dataclass(frozen=True)
class Prediction:
    key: Identity
    text: str


@dataclass(frozen=True)
class Pair:
    reference: EvaluationRecord
    prediction: Prediction | None


def align(
    references: Iterable[EvaluationRecord],
    predictions: Iterable[Prediction],
    *,
    split: str,
    subset: Iterable[int] | None = None,
) -> list[Pair]:
    """An explicit subset defines the denominator. Preserve missing predictions."""
    if split not in dict(FL.splits):
        raise ValueError("Unknown FinLFQA split")

    def check(key: Identity):
        if (key.benchmark, key.revision, key.split) != (
            FL.name,
            FL.revision,
            split,
        ) or type(key.original_id) != int:
            raise ValueError("Wrong benchmark, split, revision or ID type")
        if key.original_id not in FL_IDS[split]:
            raise ValueError("ID outside the official split")
        return key.original_id

    by_id = {}
    for ref in references:
        rid = check(ref.key)
        if rid in by_id:
            raise ValueError("Duplicate reference ID")
        by_id[rid] = ref
    requested = list(by_id) if subset is None else list(subset)
    if any(type(x) != int or x not in by_id for x in requested) or len(
        requested
    ) != len(set(requested)):
        raise ValueError("Unknown or duplicate subset ID")
    expected = set(requested)
    actual = {}
    for pred in predictions:
        rid = check(pred.key)
        if rid not in expected:
            raise ValueError("Unknown or out-of-subset prediction ID")
        if rid in actual:
            raise ValueError("Duplicate prediction ID")
        actual[rid] = pred
    return [Pair(by_id[k], actual.get(k)) for k in requested]
