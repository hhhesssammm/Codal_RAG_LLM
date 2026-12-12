from types import SimpleNamespace
import pytest
from codal_rag.financial.calculation import number, validate_calculation
from codal_rag.financial.taxonomy import TAXONOMY


def test_units_and_controls():
    assert number("(۱٬۲۳۴٫۵)") == -1234.5 and number("−٣") == -3
    assert len(TAXONOMY) == 13
    ev = SimpleNamespace(text="1403 ۲ تومان و ۱۰ ریال", heading_path=[], year="1403")
    a = dict(
        value="۲",
        quote="۲ تومان",
        unit="تومان",
        period="1403",
        evidence_id="x",
        offset=5,
        scope="separate",
        basis="actual",
        presentation="original",
        role="current_assets",
    )
    b = dict(
        a,
        value="10",
        quote="۱۰ ریال",
        unit="ریال",
        offset=15,
        role="current_liabilities",
    )
    b["offset"] = ev.text.index("۱۰")

    def run(op="current_ratio", result="2", unit="ratio"):
        return validate_calculation(
            dict(operation=op, result=result, result_unit=unit, operands=[a, b]),
            {"x": ev},
            strict=True,
        )

    assert run()["computed_result"] == "2"
    assert run("working_capital", "10", "ریال")["valid"]
    for k, v in (
        ("basis", "forecast"),
        ("scope", "consolidated"),
        ("presentation", "restated"),
        ("period", "1401"),
        ("offset", 0),
    ):
        old = b[k]
        b[k] = v
        with pytest.raises(ValueError):
            run()
        b[k] = old
    with pytest.raises(ValueError):
        run("arbitrary")
    for value in ("0", "(۱)"):
        ev.text = "1403 ۲ تومان و 1402 " + value + " ریال"
        b.update(
            quote=value + " ریال",
            offset=ev.text.index(value + " ریال"),
            value=value,
            period="1402",
        )
        with pytest.raises(ValueError, match="zero|Negative base"):
            run("percentage_change", "0", "%")
