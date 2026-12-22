"""Small, explicit financial arithmetic checks; no execution of generated code."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from codal_rag.financial.policy import FinancialValidationPolicy
import re

from codal_rag.retrieval.scope import canonical


UNIT_SCALE = {
    "تومان": Decimal(10),
    "هزار تومان": Decimal(10**4),
    "میلیون تومان": Decimal(10**7),
    "میلیارد تومان": Decimal(10**10),
    "ریال": Decimal(1),
    "هزار ریال": Decimal(1000),
    "میلیون ریال": Decimal(10**6),
    "میلیارد ریال": Decimal(10**9),
    "rial": Decimal(1),
    "million rial": Decimal(10**6),
    "billion rial": Decimal(10**9),
    "%": Decimal(1),
    "درصد": Decimal(1),
}


# A bare dollar sign cannot establish the jurisdiction of a dollar currency.
CURRENCIES = {
    "usd": "usd",
    "us$": "usd",
    "$": "dollar",
    "eur": "eur",
    "€": "eur",
    "gbp": "gbp",
    "£": "gbp",
}
SCALES = {"": 1, "thousand": 1000, "million": 10**6, "billion": 10**9}
for currency in CURRENCIES:
    for scale, factor in SCALES.items():
        UNIT_SCALE[f"{currency} {scale}".strip()] = Decimal(factor)

_CURRENCY = r"(?:us\$|usd\b|eur\b|gbp\b|[$€£])"
_SCALE = r"(?:thousand|million|billion)"
_DIGITS = r"\d+(?:,\d+)*(?:\.\d+)?"
_VALUE = rf"(?:\({_DIGITS}%?\)|[+-]?{_DIGITS})"
_UNIT = "|".join(re.escape(u) for u in sorted(UNIT_SCALE, key=len, reverse=True))


def _family(unit):
    if unit in {"%", "درصد"}:
        return "percent"
    return CURRENCIES.get(unit.split()[0], "rial")


def _amount_text(text):
    text = canonical(text).replace("٪", "%")
    text = re.sub(rf"\(({_DIGITS})%\)", r"(\1)%", text)
    text = re.sub(rf"([+-])({_CURRENCY})\s*({_DIGITS})", r"\2 \1\3", text)
    # Change only a matching view. Operand offsets always address the raw source.
    text = re.sub(rf"\(({_CURRENCY})\s*({_DIGITS})(\s+{_SCALE})?\)", r"\1 (\2)\3", text)
    text = re.sub(
        rf"(?<!\w)({_CURRENCY})\s*({_VALUE})(?:\s+({_SCALE})s?\b)?",
        lambda m: f"{m[2]} {m[1]}" + (f" {m[3]}" if m[3] else ""),
        text,
    )
    text = re.sub(rf"({_CURRENCY})\s+(?:in\s+)?({_SCALE})s?\b", r"\1 \2", text)
    return re.sub(rf"\b({_SCALE})s?\s+({_CURRENCY})", r"\2 \1", text)


def number(value: str) -> Decimal:
    text = canonical(value).replace("٪", "%")
    text = re.sub(rf"^(\(?)({_CURRENCY})\s*", r"\1", text)
    if text.endswith("%)%") or not re.fullmatch(rf"{_VALUE}%?", text):
        raise ValueError("Unverifiable financial number")
    text = text.removesuffix("%")
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1].removesuffix("%")
    if "," in text and not re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", text):
        raise ValueError("Malformed thousands groups")
    try:
        result = Decimal(text.replace(",", ""))
    except InvalidOperation as exc:
        raise ValueError("Invalid financial number") from exc
    if not result.is_finite():
        raise ValueError("Non-finite financial number")
    return result


def _declared_number(value, unit):
    """A currency written in the value cannot contradict its separately declared unit."""
    raw = canonical(str(value)).replace("٪", "%")
    match = re.match(rf"^\(?({_CURRENCY})", raw)
    if (match and CURRENCIES[match[1]] != _family(unit)) or (
        "%" in raw and _family(unit) != "percent"
    ):
        raise ValueError("Conflicting currency or unit in financial value")
    return number(raw)


def numeric_tokens(text: str):
    return [number(m) for m in re.findall(_VALUE, _amount_text(text))]


def quantities(text: str):
    """Match explicit amounts without equating currencies or inheriting a table unit."""
    return {
        (number(value) * UNIT_SCALE[unit], _family(unit))
        for value, unit in re.findall(
            rf"({_VALUE})\s*({_UNIT})(?!\w)", _amount_text(text)
        )
    }


def unit_names(text: str):
    return set(re.findall(rf"(?<!\w)(?:{_UNIT})(?!\w)", _amount_text(text)))


ALIASES = {
    "gross_profit_margin": "percentage",
    "operating_profit_margin": "percentage",
    "current_ratio": "ratio",
    "working_capital": "difference",
    "revenue_share": "percentage",
    "percentage_change": "percent_change",
}
ROLES = {
    "gross_profit_margin": ("gross_profit", "revenue"),
    "operating_profit_margin": ("operating_profit", "revenue"),
    "current_ratio": ("current_assets", "current_liabilities"),
    "working_capital": ("current_assets", "current_liabilities"),
    "revenue_share": ("segment_revenue", "revenue"),
}


def validate_calculation(
    check: dict,
    evidence_by_id: dict,
    *,
    strict=False,
    policy: FinancialValidationPolicy | None = None,
    defer_result=False,
) -> dict:
    """Anchored row/cell quotes plus explicit periods and units are mandatory.

    Supported operations: identity (one table reading), ratio, percentage,
    percent_change, difference, sum.
    Values are computed with Decimal; a semantic judge must still verify that
    the chosen rows/columns/concepts are appropriate for the question.
    """
    if not isinstance(check, dict):
        raise ValueError("Invalid calculation")
    requested = check.get("operation")
    check = dict(check, operation=ALIASES.get(requested, requested))
    if check.get("operation") not in {
        "identity",
        "ratio",
        "percentage",
        "percent_change",
        "difference",
        "sum",
    }:
        raise ValueError("Unsupported calculation operation")
    operands = check.get("operands")
    if not isinstance(operands, list) or len(operands) != (
        1 if check["operation"] == "identity" else 2
    ):
        raise ValueError(
            "A reading requires one anchored operand; arithmetic requires two"
        )
    if (
        requested in ROLES
        and tuple(o.get("role") for o in operands) != ROLES[requested]
    ):
        raise ValueError("Financial operand roles do not match formula")
    for key, allowed in (
        ("scope", {"consolidated", "separate"}),
        ("basis", {"actual", "forecast"}),
        ("presentation", {"original", "restated"}),
    ):
        values = {o.get(key) for o in operands}
        if (
            len(values) != 1
            or (values != {None} and not values <= allowed)
            or (strict and None in values)
        ):
            raise ValueError("Missing or incompatible accounting " + key)
    amounts, periods, families, trace = [], [], [], []
    for operand in operands:
        if not isinstance(operand, dict):
            raise ValueError("Malformed operand")
        ev = evidence_by_id.get(operand.get("evidence_id"))
        quote, period, unit = (operand.get(k) for k in ("quote", "period", "unit"))
        if not ev or any(
            not isinstance(v, str) or not v.strip() for v in (quote, period, unit)
        ):
            raise ValueError("Calculation lacks evidence, period or unit")
        if canonical(quote) not in canonical(ev.text):
            raise ValueError("Numerical quote is not in cited evidence")
        if strict and (
            type(operand.get("offset")) is not int
            or operand["offset"] < 0
            or ev.text[operand["offset"] : operand["offset"] + len(quote)] != quote
        ):
            raise ValueError("Operand needs an exact cited source location")
        value = _declared_number(operand.get("value", ""), _amount_text(unit))
        if value not in numeric_tokens(quote):
            raise ValueError("Numerical value is not in quoted row/cell")
        # Unit and period must occur in the evidence (including table headers),
        # not just in the generated arithmetic instruction.
        source = canonical(ev.text + " " + " ".join(ev.heading_path))
        unit = _amount_text(unit)
        if unit not in UNIT_SCALE or unit not in _amount_text(source):
            raise ValueError("Unverifiable numerical unit")
        explicit_amounts = quantities(quote)
        family = _family(unit)
        if (
            explicit_amounts
            and (value * UNIT_SCALE[unit], family) not in explicit_amounts
        ):
            raise ValueError("Numerical unit conflicts with the quoted amount")
        if not explicit_amounts:
            available_units = unit_names(source)
            unit_quote = operand.get("unit_quote", "")
            if unit_quote and (
                canonical(unit_quote) not in source
                or unit not in unit_names(unit_quote)
            ):
                raise ValueError("Unit header quote is not anchored")
            if unit not in available_units or (
                len(available_units) > 1 and not unit_quote
            ):
                raise ValueError(
                    "Ambiguous table units require an exact unit_quote header"
                )
        if canonical(period) not in source and canonical(period) != canonical(ev.year):
            raise ValueError("Unverifiable financial period")
        trace.append(
            dict(
                operand,
                scale=str(UNIT_SCALE[unit]),
                sign=-1 if value < 0 else int(value > 0),
            )
        )
        amounts.append(value * UNIT_SCALE[unit])
        families.append(family)
        periods.append(canonical(period))
    if len(set(families)) != 1:
        raise ValueError("Numerical unit mismatch")
    op = check["operation"]
    if op != "percent_change" and len(set(periods)) != 1:
        raise ValueError("Calculation periods must align")
    if op == "percent_change" and len(set(periods)) != 2:
        raise ValueError("Percent change requires distinct explicitly cited periods")
    a, b = amounts[0], amounts[1] if len(amounts) == 2 else Decimal(1)
    if op in {"ratio", "percentage", "percent_change"} and b == 0:
        raise ValueError("Division by zero")
    if op == "percent_change" and b < 0:
        raise ValueError("Negative base requires explicit financial review")
    if (
        op == "percent_change"
        and all(re.fullmatch(r"\d{4}", v) for v in periods)
        and periods[0] <= periods[1]
    ):
        raise ValueError("Current period must follow base period")
    if (
        policy is not None
        and op == "percent_change"
        and not all(re.fullmatch(r"\d{4}", v) for v in periods)
    ):
        raise ValueError("Unverified period order requires expert review")
    if families[0] == "percent":
        raise ValueError(
            "Percentage operands require an explicit percentage-point policy"
        )
    actual = {
        "identity": lambda: a,
        "sum": lambda: a + b,
        "difference": lambda: a - b,
        "ratio": lambda: a / b,
        "percentage": lambda: 100 * a / b,
        "percent_change": lambda: 100 * (a - b) / abs(b),
    }[op]()
    result_unit = _amount_text(check.get("result_unit", ""))
    if op in {"sum", "difference", "identity"}:
        if result_unit not in UNIT_SCALE or _family(result_unit) != families[0]:
            raise ValueError("A monetary result requires a known unit")
        actual /= UNIT_SCALE[result_unit]
    elif op in {"percentage", "percent_change"} and result_unit not in {"%", "درصد"}:
        raise ValueError("Percentage result unit must be percent")
    elif op == "ratio" and result_unit != "ratio":
        raise ValueError("Ratio result must be dimensionless")
    expected = _declared_number(check.get("result", ""), result_unit)
    if policy is not None:
        if not policy.accepts(actual, expected, result_unit):
            raise ValueError("Result outside registered policy")
    elif not defer_result and abs(actual - expected) > Decimal("0.01"):
        # Historical compatibility only. V4 evaluation supplies an explicit policy.
        raise ValueError(
            "Incorrect numerical reasoning (absolute rounding tolerance 0.01)"
        )
    return {
        "valid": None if defer_result else True,
        "computed_result": str(actual),
        "result_unit": result_unit,
        "operation": requested,
        "operands": trace,
        "validation": "pending_result_policy"
        if defer_result
        else "deterministic_arithmetic_with_anchored_operands",
    }


def unsupported_causality(claim: str) -> bool:
    text = canonical(claim)
    return any(
        term in text
        for term in ("caused", "causes", "because of", "باعث", "موجب", "به علت")
    )


def unqualified_distress(claim: str) -> bool:
    text = canonical(claim)
    distress = any(
        w in text for w in ("ورشکست", "درماندگی مالی", "financial distress", "bankrupt")
    )
    qualified = any(
        w in text for w in ("ممکن", "احتمال", "may", "could", "risk", "ریسک")
    )
    return distress and not qualified
