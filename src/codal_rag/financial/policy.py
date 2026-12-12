"""Numerical rules are supplied by the research team, never inferred from the answer."""

from dataclasses import dataclass
import decimal
from decimal import Decimal
from types import SimpleNamespace
import re
from codal_rag.financial.calculation import (
    number,
    numeric_tokens,
    quantities,
    validate_calculation,
)
from codal_rag.retrieval.scope import canonical

ROUNDINGS = {key for key in vars(decimal) if key.startswith("ROUND_")}


@dataclass(frozen=True)
class FinancialValidationPolicy:
    version: str
    absolute_tolerance: str
    precision: int
    rounding_mode: str
    result_unit: str
    status: str
    relative_tolerance: str | None = None
    approved_by: str | None = None

    def __post_init__(self):
        if (
            self.version != "financial/1"
            or type(self.precision) is not int
            or self.precision < 0
            or self.rounding_mode not in ROUNDINGS
            or not isinstance(self.result_unit, str)
            or not self.result_unit.strip()
            or self.status not in {"provisional", "approved"}
            or self.status == "approved"
            and (not isinstance(self.approved_by, str) or not self.approved_by.strip())
        ):
            raise ValueError("Invalid financial validation policy")
        if number(self.absolute_tolerance) < 0 or (
            self.relative_tolerance is not None and number(self.relative_tolerance) < 0
        ):
            raise ValueError("Negative tolerance")

    def accepts(self, actual: Decimal, reported: Decimal, unit: str) -> bool:
        if canonical(self.result_unit) != canonical(unit):
            return False
        rounded = actual.quantize(
            Decimal(1).scaleb(-self.precision), rounding=self.rounding_mode
        )
        tolerance = number(self.absolute_tolerance)
        if self.relative_tolerance is not None:
            tolerance = max(tolerance, abs(rounded) * number(self.relative_tolerance))
        return abs(rounded - reported) <= tolerance


def policy_for(claim):
    try:
        return FinancialValidationPolicy(**claim["financial_policy"])
    except (TypeError, KeyError, AttributeError) as exc:
        raise ValueError("Explicit financial policy required") from exc


def validate_reference(c, docs, *, official=False, require_marker=False):
    """Check gold arithmetic against *canonical* references before any retrieval."""
    keys = (
        "numerical_ground_truth",
        "expected_units",
        "expected_financial_period",
        "expected_calculation",
        "operands",
        "financial_policy",
    )
    marker = c.get("numeric")
    has_fields = any(c.get(k) is not None for k in keys)
    has_digits = bool(re.search(r"\d", c["claim_text"]))
    if marker is not None and type(marker) is not bool:
        raise ValueError("Invalid numeric flag")
    if marker is False and has_fields:
        raise ValueError("Non-numeric claim has numeric fields")
    if not has_fields and marker is not True:
        if quantities(c["claim_text"]):
            raise ValueError("An explicit financial amount needs a numerical reference")
        if (has_digits or require_marker) and marker is not False:
            raise ValueError("Classify numeric claims explicitly")
        if has_digits and not str(c.get("non_numeric_reason") or "").strip():
            raise ValueError("Explain non-quantitative digits such as dates")
        return False
    if any(c.get(k) in (None, "") for k in keys):
        raise ValueError("Missing numerical claim reference")
    policy = policy_for(c)
    if official and policy.status != "approved":
        raise ValueError("Financial expert approval required")
    operands = c["operands"]
    if (
        not isinstance(operands, list)
        or not operands
        or any(
            not isinstance(o, dict)
            or not isinstance(o.get("role"), str)
            or not o["role"].strip()
            for o in operands
        )
    ):
        raise ValueError("Operand roles required")
    if not isinstance(c["expected_financial_period"], str) or canonical(
        c["expected_financial_period"]
    ) != canonical(operands[0].get("period")):
        raise ValueError("Reference period mismatch")
    ids = {o.get("evidence_id") for o in operands}
    if not any(
        ids <= {s["evidence_id"] for s in group} for group in c["evidence_sets"]
    ):
        raise ValueError("Operands must belong to one sufficient evidence set")
    evidence = {}
    for group in c["evidence_sets"]:
        for s in group:
            doc = docs[s["document_id"]]
            block = next(b for b in doc["blocks"] if b["block_id"] == s["block_id"])
            evidence[s["evidence_id"]] = SimpleNamespace(
                text=s["text"],
                heading_path=block["heading_path"],
                year=doc["metadata"]["financial_year"],
            )
    check = dict(
        operation=c["expected_calculation"],
        operands=operands,
        result=c["numerical_ground_truth"],
        result_unit=c["expected_units"],
    )
    if number(str(check["result"])) not in numeric_tokens(c["claim_text"]):
        raise ValueError("Reference result missing from claim")
    stated = quantities(c["claim_text"])
    if stated and canonical(check["result_unit"]) != "ratio":
        expected = quantities(f"{check['result']} {check['result_unit']}")
        if expected and not stated.intersection(expected):
            raise ValueError("Reference result unit conflicts with claim text")
    try:
        validate_calculation(check, evidence, strict=True, policy=policy)
    except (decimal.DecimalException, AttributeError, TypeError, KeyError) as exc:
        raise ValueError("Invalid anchored numeric reference") from exc
    return True


def compare_prediction(g, p, cited):
    policy = policy_for(g)
    calc = p.get("calculation")
    if not calc or not p.get("calculation_check"):
        return False
    try:
        if calc["operation"] != g["expected_calculation"] or len(
            calc["operands"]
        ) != len(g["operands"]):
            return False
        evidence = {
            h["chunk"]["chunk_id"]: SimpleNamespace(**h["chunk"]) for h in cited
        }
        validate_calculation(calc, evidence, strict=True, policy=policy)
        for expected, found in zip(g["operands"], calc["operands"]):
            if any(
                canonical(expected[k]) != canonical(found[k])
                for k in ("role", "period", "scope", "basis", "presentation", "unit")
            ) or number(str(expected["value"])) != number(str(found["value"])):
                return False
        return policy.accepts(
            number(str(g["numerical_ground_truth"])),
            number(str(calc["result"])),
            calc["result_unit"],
        )
    except (ValueError, TypeError, AttributeError, KeyError, decimal.DecimalException):
        return False
