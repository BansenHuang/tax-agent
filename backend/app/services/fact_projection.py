import uuid
from typing import Any

from sqlmodel import Session

from app.models import FactConflict, WorkspaceChatMessage, WorkspaceInput
from app.repositories import fact as fact_repository
from app.repositories import workspace_input as input_repository
from app.schemas.group_portrait import (
    GroupPortraitContent,
    PortraitRelation,
    PortraitTransaction,
    SourceRef,
)
from app.services import fact


def _same_text(left: str | None, right: str | None) -> bool:
    """比较实例身份文字，不使用金额等可变值。"""
    return (left or "").strip().casefold() == (right or "").strip().casefold()


def _unique_sources(item: dict[str, Any]) -> dict[str, Any]:
    """合并同一实例不同字段共用的出处，避免界面重复显示。"""
    refs = item.get("sources", [])
    item["sources"] = list(
        {
            (ref.source_type, ref.source_id, ref.page, ref.quote): ref for ref in refs
        }.values()
    )
    return item


def _existing_instances(
    session: Session, workspace_id: uuid.UUID
) -> GroupPortraitContent:
    """从当前事实视图重建关系身份，避免重新提取时重复分配 ID。"""
    values = fact.current_values(session, workspace_id)
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for key, value in values.items():
        parts = key.split("/")
        if parts[0] == "relation" and len(parts) == 4:
            groups.setdefault((parts[1], parts[2]), {"id": parts[2]})[parts[3]] = value
        elif parts[0] == "transaction" and len(parts) == 3:
            groups.setdefault(("transaction", parts[1]), {"id": parts[1]})[parts[2]] = (
                value
            )
    content = GroupPortraitContent()
    for (kind, _), fields in groups.items():
        if not fields.get("source") or not fields.get("target"):
            continue
        if kind == "transaction":
            if fields.get("type"):
                content.transactions.append(PortraitTransaction.model_validate(fields))
        else:
            getattr(content, kind).append(PortraitRelation.model_validate(fields))
    return content


def _assign_entity_keys(
    session: Session,
    workspace_id: uuid.UUID,
    content: GroupPortraitContent,
    previous: GroupPortraitContent,
) -> None:
    """按法人与名称匹配旧实体，避免重提取制造重复公司。"""
    old_keys = {item.key for item in previous.entities}
    remap: dict[str, str] = {}
    for index, entity in enumerate(content.entities):
        if entity.key in old_keys:
            continue
        approved_new = any(
            row.status == "resolved"
            and row.resolved_id == entity.key
            and row.candidate.get("kind") == "entity"
            and row.candidate.get("index") == index
            for row in fact_repository.conflicts(session, workspace_id)
        )
        if approved_new:
            continue
        candidates = [
            item for item in previous.entities if _same_text(item.name, entity.name)
        ]
        if len(candidates) == 1:
            remap[entity.key] = candidates[0].key
            entity.key = candidates[0].key
        elif len(candidates) > 1 or previous.entities:
            session.add(
                FactConflict(
                    workspace_id=workspace_id,
                    candidate={
                        "kind": "entity",
                        "index": index,
                        "value": entity.model_dump(mode="json"),
                    },
                    possible_fact_keys=[
                        item.key for item in (candidates or previous.entities)
                    ],
                )
            )
            session.commit()
            raise ValueError("Entity identity is unverified; resolve the conflict")
    if len({item.key for item in content.entities}) != len(content.entities):
        raise ValueError("Duplicate entity identity in portrait draft")
    names = [(item.name.strip().casefold(), item.country) for item in content.entities]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate entity candidate in portrait draft")
    for relation in (
        content.ownership
        + content.business_flows
        + content.money_flows
        + content.transactions
    ):
        relation.source = remap.get(relation.source, relation.source)
        relation.target = remap.get(relation.target, relation.target)


def _assign_relation_ids(
    session: Session,
    workspace_id: uuid.UUID,
    content: GroupPortraitContent,
    previous: GroupPortraitContent | None,
) -> None:
    """先匹配既有关系和交易，再为确认的新实例分配 ID。"""
    for kind in ("ownership", "business_flows", "money_flows"):
        old: list[PortraitRelation] = getattr(previous, kind) if previous else []
        seen: set[tuple[str, str, str]] = set()
        for index, item in enumerate(getattr(content, kind)):
            identity = (
                item.source,
                item.target,
                (item.description or "").strip().casefold(),
            )
            if identity in seen:
                raise ValueError("Duplicate relation candidate in portrait draft")
            seen.add(identity)
            if item.id:
                approved_new = any(
                    conflict.status == "resolved"
                    and conflict.resolved_id == item.id
                    and conflict.candidate.get("kind") == kind
                    and conflict.candidate.get("index") == index
                    for conflict in fact_repository.conflicts(session, workspace_id)
                )
                if approved_new or any(candidate.id == item.id for candidate in old):
                    continue
                # 模型给出的候选 ID 不具有权威性；先按关系内容匹配现有实例。
                item.id = None
            candidates = [
                candidate
                for candidate in old
                if candidate.source == item.source and candidate.target == item.target
            ]
            exact_identity = bool(candidates)
            if not candidates:
                candidates = [
                    candidate
                    for candidate in old
                    if candidate.source == item.source
                    or candidate.target == item.target
                    or _same_text(candidate.description, item.description)
                ]
            if len(candidates) > 1:
                exact = [
                    candidate
                    for candidate in candidates
                    if _same_text(candidate.description, item.description)
                ]
                if len(exact) == 1:
                    candidates = exact
            if (
                exact_identity
                and len(candidates) == 1
                and _same_text(candidates[0].description, item.description)
            ):
                item.id = candidates[0].id or str(uuid.uuid4())
            elif candidates:
                session.add(
                    FactConflict(
                        workspace_id=workspace_id,
                        candidate={
                            "kind": kind,
                            "index": index,
                            "value": item.model_dump(mode="json"),
                        },
                        possible_fact_keys=[
                            str(candidate.id) for candidate in candidates
                        ],
                    )
                )
                session.commit()
                raise ValueError("Relation identity is ambiguous; resolve the conflict")
            else:
                item.id = str(uuid.uuid4())
    old_transactions: list[PortraitTransaction] = (
        previous.transactions if previous else []
    )
    seen_transactions: set[tuple[str, str, str, str, str]] = set()
    for index, item in enumerate(content.transactions):
        identity = (
            item.source,
            item.target,
            item.type.strip().casefold(),
            (item.period or "").strip().casefold(),
            (item.description or "").strip().casefold(),
        )
        if identity in seen_transactions:
            raise ValueError("Duplicate transaction candidate in portrait draft")
        seen_transactions.add(identity)
        if item.id:
            approved_new = any(
                conflict.status == "resolved"
                and conflict.resolved_id == item.id
                and conflict.candidate.get("kind") == "transaction"
                and conflict.candidate.get("index") == index
                for conflict in fact_repository.conflicts(session, workspace_id)
            )
            if approved_new or any(
                candidate.id == item.id for candidate in old_transactions
            ):
                continue
            # 交易候选同样不能用模型生成的 ID 跳过实例匹配。
            item.id = None
        candidates = [
            candidate
            for candidate in old_transactions
            if candidate.source == item.source
            and candidate.target == item.target
            and _same_text(candidate.type, item.type)
            and _same_text(candidate.period, item.period)
        ]
        exact_identity = bool(candidates)
        if not candidates:
            candidates = [
                candidate
                for candidate in old_transactions
                if (
                    _same_text(candidate.type, item.type)
                    and _same_text(candidate.period, item.period)
                )
                or (candidate.source == item.source and candidate.target == item.target)
            ]
        if len(candidates) > 1:
            exact = [
                candidate
                for candidate in candidates
                if _same_text(candidate.description, item.description)
            ]
            if len(exact) == 1:
                candidates = exact
        if (
            exact_identity
            and len(candidates) == 1
            and _same_text(candidates[0].description, item.description)
        ):
            item.id = candidates[0].id or str(uuid.uuid4())
        elif candidates:
            session.add(
                FactConflict(
                    workspace_id=workspace_id,
                    candidate={
                        "kind": "transaction",
                        "index": index,
                        "value": item.model_dump(mode="json"),
                    },
                    possible_fact_keys=[str(candidate.id) for candidate in candidates],
                )
            )
            session.commit()
            raise ValueError("Transaction identity is ambiguous; resolve the conflict")
        else:
            item.id = str(uuid.uuid4())


def _flatten(content: GroupPortraitContent) -> list[tuple[str, Any, list[SourceRef]]]:
    """将画像拆成稳定字段路径及其来源。"""
    result: list[tuple[str, Any, list[SourceRef]]] = []
    for entity in content.entities:
        for field in ("name", "country", "region", "tax_residence", "functions"):
            value = getattr(entity, field)
            if value is not None:
                result.append((f"entity/{entity.key}/{field}", value, entity.sources))
    for kind in ("ownership", "business_flows", "money_flows"):
        for relation in getattr(content, kind):
            if not relation.id:
                raise ValueError("Relation ID is missing")
            for field in (
                "source",
                "target",
                "description",
                "percentage",
                "amount",
                "currency",
            ):
                value = getattr(relation, field)
                if value is not None:
                    result.append(
                        (
                            f"relation/{kind}/{relation.id}/{field}",
                            value,
                            relation.sources,
                        )
                    )
    for transaction in content.transactions:
        if not transaction.id:
            raise ValueError("Transaction ID is missing")
        for field in (
            "source",
            "target",
            "type",
            "period",
            "amount",
            "currency",
            "interest_rate",
            "description",
        ):
            value = getattr(transaction, field)
            if value is not None:
                result.append(
                    (
                        f"transaction/{transaction.id}/{field}",
                        value,
                        transaction.sources,
                    )
                )
    draft = content.calculator_draft
    if draft.fiscal_year is not None:
        result.append(("calculator/fiscal_year", draft.fiscal_year, draft.sources))
    for revenue in draft.consolidated_revenues:
        result.append(
            (f"calculator/revenue/{revenue.year}", str(revenue.amount), draft.sources)
        )
    names = {entity.name: entity.key for entity in content.entities}
    for entity in draft.entities:
        entity_key = names.get(entity.name)
        if entity_key is None:
            raise ValueError("Calculator entity has no matching portrait entity")
        result.append(
            (
                f"calculator/entity/{entity_key}/jurisdiction",
                entity.jurisdiction,
                draft.sources,
            )
        )
        for field in (
            "financial_accounting_net_income",
            "net_taxes_expense",
            "current_tax_expense",
            "other_income_adjustments",
            "other_covered_tax_adjustments",
            "eligible_payroll",
            "eligible_tangible_assets",
        ):
            value = getattr(entity, field)
            if value is not None:
                result.append(
                    (
                        f"calculator/entity/{entity_key}/{field}",
                        str(value),
                        draft.sources,
                    )
                )
    for jurisdiction in draft.jurisdictions:
        for field in ("additional_current_topup_tax", "domestic_topup_tax"):
            value = getattr(jurisdiction, field)
            if value is not None:
                result.append(
                    (
                        f"calculator/jurisdiction/{jurisdiction.name}/{field}",
                        str(value),
                        draft.sources,
                    )
                )
    return result


def current_content(session: Session, workspace_id: uuid.UUID) -> GroupPortraitContent:
    """只用当前有效事实重建供画像、Agent 和计算器读取的内容。"""
    from app.schemas.group_portrait import CalculatorDraft, PortraitEntity
    from app.schemas.pillar_two import (
        PillarTwoEntity,
        PillarTwoJurisdictionInput,
        PillarTwoRevenue,
    )

    entities: dict[str, dict[str, Any]] = {}
    relations: dict[tuple[str, str], dict[str, Any]] = {}
    transactions: dict[str, dict[str, Any]] = {}
    calculator_entities: dict[str, dict[str, Any]] = {}
    calculator_jurisdictions: dict[str, dict[str, Any]] = {}
    revenues: list[PillarTwoRevenue] = []
    fiscal_year: int | None = None
    calculator_sources: list[SourceRef] = []
    for row in fact_repository.current(session, workspace_id):
        parts = row.fact_key.split("/")
        refs = [
            SourceRef(
                input_id=ref.source_id if ref.source_type != "chat" else None,
                source_type=ref.source_type,
                source_id=ref.source_id,
                page=ref.page,
                quote=ref.quote,
            )
            for ref in fact_repository.provenance(session, row.id)
            if ref.active
        ]
        value = row.value["value"]
        if parts[0] == "entity" and len(parts) == 3:
            item = entities.setdefault(parts[1], {"key": parts[1], "sources": []})
            item[parts[2]] = value
            item["sources"].extend(refs)
        elif parts[0] == "relation" and len(parts) == 4:
            item = relations.setdefault(
                (parts[1], parts[2]), {"id": parts[2], "sources": []}
            )
            item[parts[3]] = value
            item["sources"].extend(refs)
        elif parts[0] == "transaction" and len(parts) == 3:
            item = transactions.setdefault(parts[1], {"id": parts[1], "sources": []})
            item[parts[2]] = value
            item["sources"].extend(refs)
        elif parts[:2] == ["calculator", "entity"] and len(parts) == 4:
            item = calculator_entities.setdefault(parts[2], {})
            item[parts[3]] = value
            calculator_sources.extend(refs)
        elif parts[:2] == ["calculator", "jurisdiction"] and len(parts) == 4:
            item = calculator_jurisdictions.setdefault(parts[2], {"name": parts[2]})
            item[parts[3]] = value
            calculator_sources.extend(refs)
        elif parts[:2] == ["calculator", "revenue"] and len(parts) == 3:
            revenues.append(PillarTwoRevenue(year=int(parts[2]), amount=value))
            calculator_sources.extend(refs)
        elif row.fact_key == "calculator/fiscal_year":
            fiscal_year = int(value)
            calculator_sources.extend(refs)
    content = GroupPortraitContent()
    content.entities = [
        PortraitEntity.model_validate(_unique_sources(item))
        for item in entities.values()
        if item.get("name")
    ]
    for (kind, _), item in relations.items():
        if item.get("source") and item.get("target"):
            getattr(content, kind).append(
                PortraitRelation.model_validate(_unique_sources(item))
            )
    content.transactions = [
        PortraitTransaction.model_validate(_unique_sources(item))
        for item in transactions.values()
        if item.get("source") and item.get("target") and item.get("type")
    ]
    entity_names = {entity.key: entity.name for entity in content.entities}
    sorted_revenues: list[PillarTwoRevenue] = sorted(
        revenues, key=lambda item: item.year
    )
    draft = CalculatorDraft(
        fiscal_year=fiscal_year,
        consolidated_revenues=sorted_revenues,
    )
    for key, fields in calculator_entities.items():
        if key in entity_names and fields.get("jurisdiction"):
            draft.entities.append(
                PillarTwoEntity.model_validate({"name": entity_names[key], **fields})
            )
    draft.jurisdictions = [
        PillarTwoJurisdictionInput.model_validate(item)
        for item in calculator_jurisdictions.values()
    ]
    draft.sources = list(
        {
            (ref.source_id, ref.page, ref.quote): ref for ref in calculator_sources
        }.values()
    )
    content.calculator_draft = draft
    return content


def draft_diff(
    session: Session, workspace_id: uuid.UUID, content: GroupPortraitContent
) -> list[dict[str, Any]]:
    """展示草稿相对当前有效事实的字段差异，供确认前核对。"""
    current = fact.current_values(session, workspace_id)
    comparable = content.model_copy(deep=True)
    current_entities = current_content(session, workspace_id).entities
    for entity in comparable.entities:
        if f"entity/{entity.key}/name" in current:
            continue
        matches = [old for old in current_entities if _same_text(old.name, entity.name)]
        if len(matches) == 1:
            entity.key = matches[0].key
    for kind in ("ownership", "business_flows", "money_flows"):
        setattr(
            comparable, kind, [item for item in getattr(comparable, kind) if item.id]
        )
    comparable.transactions = [item for item in comparable.transactions if item.id]
    try:
        candidates = _flatten(comparable)
    except ValueError:
        candidates = [
            (f"entity/{entity.key}/{field}", getattr(entity, field), entity.sources)
            for entity in comparable.entities
            for field in ("name", "country", "region", "tax_residence", "functions")
            if getattr(entity, field) is not None
        ]
    changes = [
        {
            "fact_key": key,
            "old": current.get(key),
            "new": value,
            "change": "replace" if key in current else "add",
        }
        for key, value, _ in candidates
        if key not in current or current[key] != value
    ]
    for kind in ("ownership", "business_flows", "money_flows", "transactions"):
        for index, item in enumerate(getattr(content, kind)):
            if item.id is None:
                changes.append(
                    {
                        "fact_key": f"{kind}/candidate/{index}",
                        "old": None,
                        "new": item.model_dump(mode="json"),
                        "change": "match_or_create",
                    }
                )
    return changes


def confirm_content(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    content: GroupPortraitContent,
) -> GroupPortraitContent:
    """确认画像时写入字段版本，保持旧值及来源可审计。"""
    previous = _existing_instances(session, workspace_id)
    previous.entities = current_content(session, workspace_id).entities
    _assign_entity_keys(session, workspace_id, content, previous)
    _assign_relation_ids(session, workspace_id, content, previous)
    keys = [key for key, _, _ in _flatten(content)]
    if len(keys) != len(set(keys)):
        raise ValueError("Duplicate fact key in portrait draft")
    for key, value, original_refs in _flatten(content):
        refs = (
            [content.review_sources[key]]
            if key in content.review_sources
            else original_refs
        )
        if not refs:
            raise ValueError(f"Fact has no source: {key}")
        for ref in refs:
            if ref.source_type == "chat":
                if ref.source_id is None:
                    raise ValueError("Chat source ID is missing")
                message = session.get(WorkspaceChatMessage, ref.source_id)
                if message is None or message.workspace_id != workspace_id:
                    raise ValueError("Chat source is outside this Workspace")
                fact.confirm_value(
                    session=session,
                    workspace_id=workspace_id,
                    fact_key=key,
                    value=value,
                    source_type_name="chat",
                    source_id=message.id,
                    quote=ref.quote,
                    commit=False,
                )
                continue
            if ref.input_id is None:
                raise ValueError("Input source ID is missing")
            item: WorkspaceInput | None = input_repository.get_by_id(
                session=session, input_id=ref.input_id
            )
            if item is None or item.workspace_id != workspace_id or not item.active:
                raise ValueError("Fact source is not an active Workspace input")
            fact.confirm_value(
                session=session,
                workspace_id=workspace_id,
                fact_key=key,
                value=value,
                source_type_name=fact.source_type(item),
                source_id=item.id,
                quote=ref.quote,
                page=ref.page,
                commit=False,
            )
    return content
