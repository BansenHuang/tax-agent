import json
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

from app.schemas.pillar_two import PillarTwoCalculationInput
from app.services.knowledge import extract_pages
from app.services.pillar_two import calculate

ROOT = Path(__file__).resolve().parents[2]


def test_china_hong_kong_group_and_numeric_adjustment() -> None:
    """核验贯通案例的辖区汇总结果和一项数值敏感性分析。"""
    raw = json.loads(
        (ROOT / "examples/end_to_end/pillar_two_input_2026.json").read_text(
            encoding="utf-8"
        )
    )
    baseline = calculate(PillarTwoCalculationInput.model_validate(raw))
    by_name = {item.name: item for item in baseline.jurisdictions}
    assert baseline.in_scope is True
    assert by_name["中国内地"].effective_tax_rate == Decimal("0.1")
    assert by_name["中国内地"].substance_based_income_exclusion == Decimal("27.42")
    assert by_name["中国内地"].topup_tax == Decimal("6.129")
    assert by_name["香港"].topup_tax == 0

    raw["entities"][3]["current_tax_expense"] = 10
    adjusted = calculate(PillarTwoCalculationInput.model_validate(raw))
    adjusted_china = next(
        item for item in adjusted.jurisdictions if item.name == "中国内地"
    )
    assert adjusted_china.effective_tax_rate == Decimal("0.12")
    assert adjusted_china.topup_tax == Decimal("3.6774")


def test_imported_case_pdf_has_searchable_judgment_text() -> None:
    """核验共享判例 ZIP 中的原始 PDF 可以提取案号和正文。"""
    archive = ROOT / "knowledge/跨境关联交易与转让定价判例.zip"
    with ZipFile(archive) as source:
        member = next(
            name
            for name in source.namelist()
            if "儿童投资主基金案" in name and name.endswith(".pdf")
        )
        pages = extract_pages(source.read(member), member)
    assert len(pages) == 5
    assert "最高法行申1867号" in pages[0]
    assert all("\x00" not in page for page in pages)
