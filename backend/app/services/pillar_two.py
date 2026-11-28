from collections import defaultdict
from decimal import Decimal

from app.schemas.pillar_two import (
    PillarTwoCalculationInput,
    PillarTwoCalculationResult,
    PillarTwoEntity,
    PillarTwoJurisdictionResult,
)

MINIMUM_RATE = Decimal("0.15")
REVENUE_THRESHOLD = Decimal("750")
PAYROLL_RATE_2026 = Decimal("0.094")
ASSET_RATE_2026 = Decimal("0.074")


def _scope(data: PillarTwoCalculationInput) -> tuple[bool | None, list[str]]:
    """按财年前四年的收入判断集团是否达到范围门槛。"""
    years = range(data.fiscal_year - 4, data.fiscal_year)
    revenues = {item.year: item.amount for item in data.consolidated_revenues}
    missing = [
        f"consolidated_revenues[{year}]" for year in years if year not in revenues
    ]
    if missing:
        return None, missing
    return sum(revenues[year] >= REVENUE_THRESHOLD for year in years) >= 2, []


def _missing(entity: PillarTwoEntity) -> list[str]:
    """列出计算一个实体所需但尚未提供的字段。"""
    fields = (
        "financial_accounting_net_income",
        "net_taxes_expense",
        "current_tax_expense",
        "other_income_adjustments",
        "other_covered_tax_adjustments",
        "eligible_payroll",
        "eligible_tangible_assets",
    )
    return [
        f"{entity.name}.{field}" for field in fields if getattr(entity, field) is None
    ]


def _required(value: Decimal | None) -> Decimal:
    """返回已通过缺失检查的数值，防止把未知值参与计算。"""
    if value is None:
        raise ValueError("Pillar Two input is incomplete")
    return value


def calculate(data: PillarTwoCalculationInput) -> PillarTwoCalculationResult:
    """按 2026 年简化规则汇总辖区有效税率和补足税。"""
    # 首版只实现 2026 年模拟案例的过渡比例，其他年度明确报告不可计算。
    in_scope, scope_missing = _scope(data)
    grouped: dict[str, list[PillarTwoEntity]] = defaultdict(list)
    for entity in data.entities:
        grouped[entity.jurisdiction].append(entity)

    results = []
    for rule in data.jurisdictions:
        entities = grouped.get(rule.name, [])
        missing = [] if entities else [f"{rule.name}.entities"]
        for entity in entities:
            missing.extend(_missing(entity))
        if rule.additional_current_topup_tax is None:
            missing.append(f"{rule.name}.additional_current_topup_tax")
        if rule.domestic_topup_tax is None:
            missing.append(f"{rule.name}.domestic_topup_tax")
        if data.fiscal_year != 2026:
            missing.append("supported_fiscal_year: 2026")
        if in_scope is None:
            missing.extend(scope_missing)
        if missing or not in_scope:
            results.append(
                PillarTwoJurisdictionResult(
                    name=rule.name,
                    status="missing_input" if missing else "out_of_scope",
                    missing=missing,
                )
            )
            continue

        globe_income = sum(
            (
                _required(entity.financial_accounting_net_income)
                + _required(entity.net_taxes_expense)
                + _required(entity.other_income_adjustments)
                for entity in entities
            ),
            Decimal(0),
        )
        covered_taxes = sum(
            (
                _required(entity.current_tax_expense)
                + _required(entity.other_covered_tax_adjustments)
                for entity in entities
            ),
            Decimal(0),
        )
        if globe_income <= 0:
            results.append(
                PillarTwoJurisdictionResult(
                    name=rule.name,
                    status="non_positive_income",
                    missing=[],
                    globe_income=globe_income,
                    adjusted_covered_taxes=covered_taxes,
                )
            )
            continue
        etr = covered_taxes / globe_income
        sbie = sum(
            (
                _required(entity.eligible_payroll) * PAYROLL_RATE_2026
                + _required(entity.eligible_tangible_assets) * ASSET_RATE_2026
                for entity in entities
            ),
            Decimal(0),
        )
        topup = (
            max(Decimal(0), MINIMUM_RATE - etr) * max(Decimal(0), globe_income - sbie)
            + _required(rule.additional_current_topup_tax)
            - _required(rule.domestic_topup_tax)
        )
        results.append(
            PillarTwoJurisdictionResult(
                name=rule.name,
                status="calculated",
                missing=[],
                globe_income=globe_income,
                adjusted_covered_taxes=covered_taxes,
                effective_tax_rate=etr,
                substance_based_income_exclusion=sbie,
                topup_tax=max(Decimal(0), topup),
            )
        )
    return PillarTwoCalculationResult(
        fiscal_year=data.fiscal_year,
        in_scope=in_scope,
        scope_missing=scope_missing,
        jurisdictions=results,
    )
