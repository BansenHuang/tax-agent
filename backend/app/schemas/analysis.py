import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

AnalysisKind = Literal[
    "law", "case", "risk", "proposal", "tax_calculation", "scenario", "pillar_two"
]


class EvidenceRef(BaseModel):
    source_id: str = Field(min_length=1)
    page: int | None = Field(default=None, ge=1)
    quote: str = Field(min_length=1, max_length=500)


class AnalysisFinding(BaseModel):
    title: str
    description: str
    jurisdiction: str | None = None
    article: str | None = None
    rule_type: Literal["domestic", "treaty", "other"] | None = None
    tax_base_description: str | None = None
    conditions: list[str] = Field(default_factory=list)
    rate: Decimal | None = Field(default=None, ge=0, le=1)
    risk_level: Literal["low", "medium", "high", "unknown"] | None = None
    sources: list[EvidenceRef] = Field(default_factory=list)


class ProposalOption(BaseModel):
    name: str
    actions: list[str]
    tax_effect: str
    risk: str
    cost: str
    steps: list[str]
    sources: list[EvidenceRef] = Field(default_factory=list)


class AnalysisRelation(BaseModel):
    source: str
    target: str
    description: str
    sources: list[EvidenceRef] = Field(default_factory=list)


class AnalysisContent(BaseModel):
    summary: str
    findings: list[AnalysisFinding] = Field(default_factory=list)
    relations: list[AnalysisRelation] = Field(default_factory=list)
    options: list[ProposalOption] = Field(default_factory=list)
    recommended_option: str | None = None
    recommendation_reason: str | None = None
    missing: list[str] = Field(default_factory=list)


class GenerateAnalysisRequest(BaseModel):
    knowledge_document_ids: list[uuid.UUID] = Field(default_factory=list)
    workspace_input_ids: list[uuid.UUID] = Field(default_factory=list)
    subject: str = Field(default="", max_length=500)


class AnalysisReviewUpdate(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)
    missing: list[str] = Field(default_factory=list)
    review_notes: str = Field(min_length=1, max_length=2000)


class AnalysisPublic(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    kind: str
    status: str
    content: dict
    source_input_ids: list[str]
    dependencies: dict
    created_at: datetime
    updated_at: datetime
    confirmed_at: datetime | None


class KnowledgeDocumentPublic(BaseModel):
    id: uuid.UUID
    kind: str
    title: str
    jurisdiction: str
    source_url: str | None
    effective_from: datetime | None
    effective_to: datetime | None
    sha256: str
    page_count: int


class TaxCalculationRequest(BaseModel):
    transaction_name: str = Field(min_length=1, max_length=500)
    taxable_base: Decimal = Field(ge=0)
    currency: str = Field(min_length=1, max_length=20)
    law_analysis_id: uuid.UUID
    finding_index: int = Field(ge=0)
    treaty_eligible: bool | None = None
    conditions_confirmed: bool


class ScenarioRequest(BaseModel):
    calculation_id: uuid.UUID
    field: Literal[
        "taxable_base",
        "rate",
        "current_tax_expense",
        "eligible_payroll",
        "eligible_tangible_assets",
    ]
    value: Decimal = Field(ge=0)
    entity_name: str | None = None
    jurisdiction: str | None = None
    reason: str = Field(min_length=1, max_length=1000)
