from decimal import Decimal

from pydantic import BaseModel, Field


class PillarTwoRevenue(BaseModel):
    year: int
    amount: Decimal = Field(ge=0)


class PillarTwoEntity(BaseModel):
    name: str = Field(min_length=1)
    jurisdiction: str = Field(min_length=1)
    financial_accounting_net_income: Decimal | None = None
    net_taxes_expense: Decimal | None = None
    current_tax_expense: Decimal | None = None
    other_income_adjustments: Decimal | None = None
    other_covered_tax_adjustments: Decimal | None = None
    eligible_payroll: Decimal | None = Field(default=None, ge=0)
    eligible_tangible_assets: Decimal | None = Field(default=None, ge=0)


class PillarTwoJurisdictionInput(BaseModel):
    name: str = Field(min_length=1)
    additional_current_topup_tax: Decimal | None = None
    domestic_topup_tax: Decimal | None = None


class PillarTwoCalculationInput(BaseModel):
    fiscal_year: int
    consolidated_revenues: list[PillarTwoRevenue]
    entities: list[PillarTwoEntity] = Field(min_length=1)
    jurisdictions: list[PillarTwoJurisdictionInput] = Field(min_length=1)


class PillarTwoJurisdictionResult(BaseModel):
    name: str
    status: str
    missing: list[str]
    globe_income: Decimal | None = None
    adjusted_covered_taxes: Decimal | None = None
    effective_tax_rate: Decimal | None = None
    substance_based_income_exclusion: Decimal | None = None
    topup_tax: Decimal | None = None


class PillarTwoCalculationResult(BaseModel):
    fiscal_year: int
    unit: str = "EUR million"
    in_scope: bool | None
    scope_missing: list[str]
    jurisdictions: list[PillarTwoJurisdictionResult]
    limitation: str = (
        "模型规则下的模拟测算；未判断真实国家的 QDMTT、IIR、UTPR 或申报义务。"
    )
