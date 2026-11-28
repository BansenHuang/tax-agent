import json
from decimal import Decimal
from pathlib import Path

from app.schemas.pillar_two import PillarTwoCalculationInput
from app.services.pillar_two import calculate


def _fixture() -> dict:
    path = (
        Path(__file__).resolve().parents[2]
        / "examples/pillar_two/fictional_group_input_2026.json"
    )
    return json.loads(path.read_text(encoding="utf-8"))


def test_simulated_group_calculation() -> None:
    result = calculate(PillarTwoCalculationInput.model_validate(_fixture()))
    by_name = {item.name: item for item in result.jurisdictions}

    assert result.in_scope is True
    assert by_name["A 国"].effective_tax_rate == Decimal("0.2")
    assert by_name["A 国"].topup_tax == 0
    assert by_name["B 国"].effective_tax_rate == Decimal("0.1")
    assert by_name["B 国"].substance_based_income_exclusion == Decimal("27.42")
    assert by_name["B 国"].topup_tax == Decimal("6.129")


def test_missing_payroll_blocks_only_affected_jurisdiction() -> None:
    data = _fixture()
    data["entities"][2]["eligible_payroll"] = None
    result = calculate(PillarTwoCalculationInput.model_validate(data))
    by_name = {item.name: item for item in result.jurisdictions}

    assert by_name["A 国"].status == "calculated"
    assert by_name["B 国"].status == "missing_input"
    assert by_name["B 国"].missing == ["星河服务.eligible_payroll"]
    assert by_name["B 国"].topup_tax is None
