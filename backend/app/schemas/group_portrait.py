import uuid
from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.schemas.pillar_two import (
    PillarTwoEntity,
    PillarTwoJurisdictionInput,
    PillarTwoRevenue,
)


class SourceRef(BaseModel):
    input_id: uuid.UUID | None = None
    source_type: str | None = None
    source_id: uuid.UUID | None = None
    page: int | None = Field(default=None, ge=1)
    quote: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def validate_source(self) -> SourceRef:
        """兼容旧输入引用，并允许明确标记聊天来源。"""
        if self.input_id is None and self.source_id is None:
            raise ValueError("Source ID is required")
        if self.source_type == "chat":
            if self.source_id is None or self.input_id is not None:
                raise ValueError("Chat source must use source_id only")
        elif self.source_id is not None and self.input_id != self.source_id:
            raise ValueError("Input source IDs must match")
        return self


class PortraitEntity(BaseModel):
    key: str = Field(min_length=1)
    name: str = Field(min_length=1)
    country: str | None = None
    region: str | None = None
    tax_residence: str | None = None
    functions: list[str] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)


class PortraitRelation(BaseModel):
    id: str | None = None
    source: str
    target: str
    description: str | None = None
    percentage: float | None = Field(default=None, ge=0, le=100)
    amount: str | None = None
    currency: str | None = None
    sources: list[SourceRef] = Field(default_factory=list)


class PortraitTransaction(BaseModel):
    id: str | None = None
    source: str
    target: str
    type: str
    period: str | None = None
    amount: str | None = None
    currency: str | None = None
    interest_rate: float | None = Field(default=None, ge=0, le=1)
    description: str | None = None
    sources: list[SourceRef] = Field(default_factory=list)


class CalculatorDraft(BaseModel):
    fiscal_year: int | None = None
    consolidated_revenues: list[PillarTwoRevenue] = Field(default_factory=list)
    entities: list[PillarTwoEntity] = Field(default_factory=list)
    jurisdictions: list[PillarTwoJurisdictionInput] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)


class GroupPortraitContent(BaseModel):
    entities: list[PortraitEntity] = Field(default_factory=list)
    ownership: list[PortraitRelation] = Field(default_factory=list)
    business_flows: list[PortraitRelation] = Field(default_factory=list)
    money_flows: list[PortraitRelation] = Field(default_factory=list)
    transactions: list[PortraitTransaction] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    calculator_draft: CalculatorDraft = Field(default_factory=CalculatorDraft)
    review_notes: str | None = None
    review_sources: dict[str, SourceRef] = Field(default_factory=dict)


class GroupPortraitReviewUpdate(BaseModel):
    tax_residences: dict[str, str | None]
    calculator_draft: CalculatorDraft
    missing: list[str]
    review_notes: str = Field(min_length=1)


class GroupPortraitPublic(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    status: str
    content: GroupPortraitContent
    source_input_ids: list[uuid.UUID]
    calculator_ready: bool
    calculator_missing: list[str]
    fact_diff: list[dict] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    confirmed_at: datetime | None
