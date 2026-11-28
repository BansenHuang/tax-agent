import re
import uuid
from datetime import datetime
from typing import Any

from sqlmodel import Session, select

from app.models import (
    FactProvenance,
    Workspace,
    WorkspaceFact,
    WorkspaceInput,
    get_datetime_utc,
)
from app.repositories import fact as repository
from app.repositories import group_portrait as portrait_repository
from app.repositories import workspace_input as input_repository
from app.services import workspace

ENTITY_FIELDS = {"name", "country", "region", "tax_residence", "functions"}
RELATION_FIELDS = {
    "source",
    "target",
    "description",
    "percentage",
    "amount",
    "currency",
}
CALCULATOR_FIELDS = {
    "financial_accounting_net_income",
    "net_taxes_expense",
    "current_tax_expense",
    "other_income_adjustments",
    "other_covered_tax_adjustments",
    "eligible_payroll",
    "eligible_tangible_assets",
    "additional_current_topup_tax",
    "domestic_topup_tax",
    "jurisdiction",
}
SOURCE_TYPES = {"pdf", "txt", "text_input", "chat"}


def source_type(item: WorkspaceInput) -> str:
    """依据上传输入的实际格式标记事实来源。"""
    if item.kind == "text":
        return "text_input"
    return "pdf" if (item.filename or "").lower().endswith(".pdf") else "txt"


def validate_key(key: str) -> None:
    """只接受可定位到结构化画像字段的稳定 fact key。"""
    parts = key.split("/")
    if len(key) > 500 or any(not part or part in {".", ".."} for part in parts):
        raise ValueError("Invalid fact key")
    if len(parts) == 3 and parts[0] == "entity" and parts[2] in ENTITY_FIELDS:
        return
    if (
        len(parts) == 4
        and parts[0] == "relation"
        and parts[1] in {"ownership", "business_flows", "money_flows"}
        and parts[3] in RELATION_FIELDS
    ):
        return
    if (
        len(parts) == 3
        and parts[0] == "transaction"
        and parts[2]
        in {
            "type",
            "source",
            "target",
            "period",
            "amount",
            "currency",
            "interest_rate",
            "description",
        }
    ):
        return
    if key == "calculator/fiscal_year" or re.fullmatch(
        r"calculator/revenue/\d{4}", key
    ):
        return
    if (
        len(parts) == 4
        and parts[:2] in (["calculator", "entity"], ["calculator", "jurisdiction"])
        and parts[3] in CALCULATOR_FIELDS
    ):
        return
    raise ValueError("Unsupported fact key")


def _validate_value(key: str, value: Any) -> None:
    """按字段检查类型、单位和合理范围。"""
    validate_key(key)
    field = key.split("/")[-1]
    if field == "functions":
        if not isinstance(value, list) or any(
            not isinstance(item, str) or not item.strip() for item in value
        ):
            raise ValueError("Functions must be a list of non-empty text")
    elif field in {"percentage", "interest_rate"}:
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValueError("Rate or percentage must be numeric")
        number = float(value)
        maximum = 100 if field == "percentage" else 1
        if not 0 <= number <= maximum:
            raise ValueError("Rate or percentage is out of range")
    elif field in {
        "amount",
        "eligible_payroll",
        "eligible_tangible_assets",
    } or key.startswith("calculator/revenue/"):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float, str))
            or float(value) < 0
        ):
            raise ValueError("Amount must be a non-negative number")
    elif field in {"fiscal_year"}:
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or value < 2000
            or value > 2100
        ):
            raise ValueError("Invalid fiscal year")
    elif field == "jurisdiction":
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Jurisdiction must be non-empty text")
    elif field in CALCULATOR_FIELDS:
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, (int, float, str))
        ):
            raise ValueError("Calculator value must be numeric")
    elif value is not None and not isinstance(value, str):
        raise ValueError("Fact text must be a string")


def current_values(session: Session, workspace_id: uuid.UUID) -> dict[str, Any]:
    """提供唯一的当前事实视图，不返回失效或历史版本。"""
    return {
        item.fact_key: item.value["value"]
        for item in repository.current(session, workspace_id)
    }


def can_supplement_key(key: str, values: dict[str, Any]) -> bool:
    """只允许给已识别实体或实例补充新字段，不能凭空创建第二个身份。"""
    validate_key(key)
    parts = key.split("/")
    if parts[0] == "relation" and parts[-1] in {"source", "target"}:
        return False
    if parts[0] == "transaction" and parts[-1] in {
        "source",
        "target",
        "type",
        "period",
    }:
        return False
    if key in values:
        return True
    if parts[0] == "entity":
        return f"entity/{parts[1]}/name" in values
    if parts[0] == "relation":
        prefix = "/".join(parts[:3])
        return f"{prefix}/source" in values and f"{prefix}/target" in values
    if parts[0] == "transaction":
        prefix = "/".join(parts[:2])
        return f"{prefix}/source" in values and f"{prefix}/target" in values
    if key == "calculator/fiscal_year":
        return any(item.startswith("entity/") for item in values)
    if parts[:2] == ["calculator", "revenue"]:
        return "calculator/fiscal_year" in values
    if parts[:2] == ["calculator", "entity"]:
        return f"entity/{parts[2]}/name" in values
    if parts[:2] == ["calculator", "jurisdiction"]:
        return any(
            item.startswith(f"calculator/jurisdiction/{parts[2]}/")
            or (item.endswith("/jurisdiction") and value == parts[2])
            for item, value in values.items()
        )
    return False


def history(session: Session, workspace_id: uuid.UUID, fact_key: str) -> list[dict]:
    """返回事实值及每个版本的完整来源审计轨迹。"""
    validate_key(fact_key)
    return [
        {
            "id": str(item.id),
            "version": item.version,
            "value": item.value["value"],
            "status": item.status,
            "active": item.active,
            "created_at": item.created_at.isoformat(),
            "confirmed_at": item.confirmed_at.isoformat()
            if item.confirmed_at
            else None,
            "superseded_at": item.superseded_at.isoformat()
            if item.superseded_at
            else None,
            "sources": [
                {
                    "source_type": ref.source_type,
                    "source_id": str(ref.source_id),
                    "page": ref.page,
                    "quote": ref.quote,
                    "active": ref.active,
                    "created_at": ref.created_at.isoformat(),
                    "archived_at": ref.archived_at.isoformat()
                    if ref.archived_at
                    else None,
                }
                for ref in repository.provenance(session, item.id)
            ],
        }
        for item in repository.versions(session, workspace_id, fact_key)
    ]


def confirm_value(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    fact_key: str,
    value: Any,
    source_type_name: str,
    source_id: uuid.UUID,
    quote: str,
    page: int | None = None,
    commit: bool = True,
) -> WorkspaceFact:
    """原子覆盖事实值；同值时仅增加有效来源。"""
    _validate_value(fact_key, value)
    if source_type_name not in SOURCE_TYPES or not quote.strip():
        raise ValueError("Valid fact source is required")
    session.exec(
        select(Workspace).where(Workspace.id == workspace_id).with_for_update()
    ).one()
    versions = repository.versions(session, workspace_id, fact_key)
    current = next((item for item in versions if item.active), None)
    now = get_datetime_utc()
    if current and current.value.get("value") == value:
        fact = current
    elif (
        not current
        and versions
        and versions[0].status == "unsupported"
        and versions[0].value.get("value") == value
    ):
        fact = versions[0]
        fact.status = "confirmed"
        fact.active = True
        fact.confirmed_at = now
        session.add(fact)
    else:
        if current:
            current.status = "superseded"
            current.active = False
            current.superseded_at = now
            session.add(current)
            session.flush()
        fact = WorkspaceFact(
            workspace_id=workspace_id,
            fact_key=fact_key,
            version=max((item.version for item in versions), default=0) + 1,
            value={"value": value},
            status="confirmed",
            active=True,
            confirmed_at=now,
        )
        session.add(fact)
        session.flush()
    refs = repository.provenance(session, fact.id)
    existing = next(
        (
            ref
            for ref in refs
            if ref.source_type == source_type_name
            and ref.source_id == source_id
            and ref.page == page
            and ref.quote == quote
        ),
        None,
    )
    if existing:
        if not existing.active:
            existing.active = True
            existing.archived_at = None
            session.add(existing)
    else:
        session.add(
            FactProvenance(
                fact_id=fact.id,
                source_type=source_type_name,
                source_id=source_id,
                page=page,
                quote=quote.strip(),
            )
        )
    if commit:
        session.commit()
        session.refresh(fact)
    return fact


def archive_input(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    owner_id: uuid.UUID,
    input_id: uuid.UUID,
) -> None:
    """归档输入及来源；失去最后来源的当前事实立即失效。"""
    workspace.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    item = input_repository.get_by_id(session=session, input_id=input_id)
    if item is None or item.workspace_id != workspace_id:
        raise ValueError("Input not found")
    if not item.active:
        return
    now: datetime = get_datetime_utc()
    item.active = False
    item.archived_at = now
    session.add(item)
    lost_support = False
    for ref in repository.from_source(session, input_id):
        if not ref.active:
            continue
        ref.active = False
        ref.archived_at = now
        session.add(ref)
        fact = session.get(WorkspaceFact, ref.fact_id)
        if fact and fact.workspace_id == workspace_id and fact.active:
            if not any(
                other.active and other.id != ref.id
                for other in repository.provenance(session, fact.id)
            ):
                fact.status = "unsupported"
                fact.active = False
                fact.superseded_at = now
                session.add(fact)
                lost_support = True
    portrait = portrait_repository.get_by_workspace(
        session=session, workspace_id=workspace_id
    )
    if portrait:
        portrait.updated_at = now
        if lost_support:
            portrait.status = "stale"
        session.add(portrait)
    session.commit()
