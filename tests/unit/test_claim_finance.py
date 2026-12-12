"""Synthetic decimal operands only. No scientific tolerance is defined by this fixture."""

from copy import deepcopy
from dataclasses import asdict, replace
import pytest
from codal_rag.financial.policy import FinancialValidationPolicy, validate_reference
from codal_rag.evaluation.unified import numeric
from codal_rag.benchmark.schema import snapshot, validate, validate_question
from codal_rag.documents.canonical import build, span
from codal_rag.storage.json_io import digest
from tests.unit.test_studio import sample
from tests.unit.test_documents import META


def reference():
    doc = build(META, [(1, "۱۴۰۳\n\n(۲) تومان\n\n۳ ریال")])
    _, q = sample()
    claims = []
    for i, (val, unit, result) in enumerate([(-2, "تومان", -20), (3, "ریال", 3)], 1):
        block = doc["blocks"][i]
        s = span(doc, block)
        policy = FinancialValidationPolicy(
            "financial/1", "0", 0, "ROUND_HALF_EVEN", "ریال", "provisional"
        )
        op = dict(
            value=str(val),
            quote=s["text"],
            unit=unit,
            period="1403",
            evidence_id=s["evidence_id"],
            offset=0,
            scope="separate",
            basis="actual",
            presentation="original",
            role="amount",
        )
        claims.append(
            dict(
                q["gold_claims"][0],
                claim_id=str(i),
                claim_text=f"{result} ریال",
                numeric=True,
                evidence_sets=[[s]],
                expected_units="ریال",
                numerical_ground_truth=str(result),
                expected_calculation="identity",
                operands=[op],
                expected_financial_period="1403",
                financial_policy=asdict(policy),
            )
        )
    q.update(
        task_type="numerical_reasoning",
        gold_claims=claims,
        reference_answer="synthetic",
    )
    return doc, q


def test_independent_claims_and_legacy_snapshot():
    doc, q = reference()
    both = snapshot([doc], [q], "1", "1")
    assert both["schema_version"] == 4
    q = deepcopy(q)
    q["gold_claims"].pop()
    validate_question(q, {"d": doc})
    q["gold_claims"].append(
        dict(
            sample()[1]["gold_claims"][0],
            numeric=False,
            evidence_sets=q["gold_claims"][0]["evidence_sets"],
        )
    )
    validate_question(q, {"d": doc})
    q["annotation_version"] = 1
    with pytest.raises(ValueError, match="approval"):
        validate_question(q, {"d": doc}, official=True)
    q["gold_claims"][0]["financial_policy"].update(
        status="approved", approved_by="fixture"
    )
    validate_question(q, {"d": doc}, official=True)
    old = deepcopy(both)
    old["schema_version"] = 3
    old["questions"][0].update(
        numerical_ground_truth="1",
        expected_units="ریال",
        expected_calculation="sum",
        expected_financial_period="1403",
    )
    old.pop("dataset_hash")
    old["dataset_hash"] = digest(old)
    copy = deepcopy(old)
    assert validate(old) == copy


@pytest.mark.parametrize(
    "key",
    [
        "financial_policy",
        "operands",
        "expected_units",
        "expected_financial_period",
        "numerical_ground_truth",
        "expected_calculation",
    ],
)
def test_missing_numeric_reference(key):
    doc, q = reference()
    del q["gold_claims"][1][key]
    with pytest.raises(ValueError):
        validate_question(q, {"d": doc})


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("unit", "میلیون تومان"),
        ("unit", "ریال"),
        ("period", "1401"),
        ("offset", 1),
        ("role", ""),
        ("value", "2"),
    ],
)
def test_bad_gold_operand(key, value):
    doc, q = reference()
    q["gold_claims"][0]["operands"][0][key] = value
    with pytest.raises(ValueError):
        validate_question(q, {"d": doc})


def test_accounting_basis_and_policy():
    doc, q = reference()
    g = q["gold_claims"][0]
    op = dict(g["operands"][0], evidence_id="temporary")
    pred = dict(
        calculation_check={"valid": None},
        calculation=dict(
            operation="identity", result_unit="ریال", result="-20", operands=[op]
        ),
    )
    hits = [
        dict(
            chunk=dict(
                chunk_id="temporary", text=op["quote"], heading_path=[], year="1403"
            )
        )
    ]
    assert numeric(g, pred, q, hits)
    for k, v in (
        ("scope", "consolidated"),
        ("basis", "forecast"),
        ("presentation", "restated"),
        ("role", "other"),
        ("period", "1401"),
        ("unit", "ریال"),
    ):
        old = op[k]
        op[k] = v
        assert not numeric(g, pred, q, hits)
        op[k] = old
    pred["calculation"]["operation"] = "ratio"
    assert not numeric(g, pred, q, hits)
    g["expected_calculation"] = "exec"
    with pytest.raises(ValueError):
        validate_reference(g, {"d": doc})
    from decimal import Decimal

    policy = FinancialValidationPolicy(**g["financial_policy"])
    assert policy.accepts(Decimal("2.5"), Decimal("2"), "ریال")
    assert not policy.accepts(Decimal("2.5"), Decimal("3"), "ریال")
    assert replace(policy, rounding_mode="ROUND_HALF_UP").accepts(
        Decimal("2.5"), Decimal("3"), "ریال"
    )
    assert replace(policy, relative_tolerance="0.1").accepts(
        Decimal("10"), Decimal("11"), "ریال"
    )
    with pytest.raises(ValueError):
        replace(policy, absolute_tolerance="-1")


def test_dates_do_not_allow_unchecked_monetary_claims():
    doc, q = reference()
    g = q["gold_claims"][1]
    g["claim_text"] = "۳ میلیون ریال"
    with pytest.raises(ValueError, match="unit conflicts"):
        validate_reference(g, {"d": doc})
    g = dict(claim_text="۳ میلیون ریال", numeric=False, non_numeric_reason="date")
    with pytest.raises(ValueError, match="explicit financial amount"):
        validate_reference(g, {"d": doc})
    g["claim_text"] = "سال ۱۴۰۳"
    assert not validate_reference(g, {"d": doc})
