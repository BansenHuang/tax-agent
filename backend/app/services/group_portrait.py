import uuid
from contextlib import ExitStack

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.store.postgres import PostgresStore
from pydantic import ValidationError
from sqlmodel import Session

from app.agents.group_portrait import make_agent
from app.agents.group_portrait_context import PortraitContext
from app.core.config import settings
from app.models import (
    GroupPortrait,
    WorkspaceChatMessage,
    WorkspaceInput,
    get_datetime_utc,
)
from app.repositories import fact as fact_repository
from app.repositories import group_portrait as repository
from app.schemas.group_portrait import (
    GroupPortraitContent,
    GroupPortraitPublic,
    GroupPortraitReviewUpdate,
    SourceRef,
)
from app.schemas.pillar_two import PillarTwoCalculationInput
from app.services import fact_projection
from app.services import workspace_input as input_service

EXTRACTOR_VERSION = "portrait-v1"


class PortraitNotFoundError(Exception):
    pass


class PortraitStaleError(Exception):
    pass


class PortraitNotReadyError(Exception):
    def __init__(self, missing: list[str]) -> None:
        """保存阻止计算的缺失字段，供 API 返回给前端。"""
        self.missing = missing
        super().__init__("Portrait is not confirmed or calculator input is incomplete")


def _connection_url() -> str:
    """把 SQLModel 使用的数据库地址转换为 LangGraph 可直接连接的地址。"""
    # LangGraph 使用 psycopg 原生连接串，而 SQLModel 使用 SQLAlchemy 驱动标识。
    return str(settings.DATABASE_URL).replace(
        "postgresql+psycopg://", "postgresql://", 1
    )


def _namespace(owner_id: uuid.UUID, workspace_id: uuid.UUID) -> tuple[str, ...]:
    """生成长期记忆的命名空间，使不同用户和 Workspace 相互隔离。"""
    return ("group_portrait", str(owner_id), str(workspace_id))


def _thread_id(owner_id: uuid.UUID, workspace_id: uuid.UUID) -> str:
    """生成当前 Workspace 画像分析所用的 LangGraph 线程 ID。"""
    return f"group_portrait:{owner_id}:{workspace_id}"


def _input_ids(items: list[WorkspaceInput]) -> list[str]:
    """将资料 ID 转成排序后的字符串列表，用于判断画像是否过期。"""
    return sorted(str(item.id) for item in items)


def _check_sources(content: GroupPortraitContent, allowed: set[uuid.UUID]) -> None:
    """校验画像出处和关系端点，拒绝无出处或跨 Workspace 的结果。"""
    # 没有出处的公司和关系不能进入正式画像。
    if any(not entity.sources for entity in content.entities):
        raise ValueError("Agent returned an entity without source evidence")
    refs = [ref for entity in content.entities for ref in entity.sources]
    for relation in (
        content.ownership
        + content.business_flows
        + content.money_flows
        + content.transactions
    ):
        if not relation.sources:
            raise ValueError("Agent returned a relation without source evidence")
        refs.extend(relation.sources)
    refs.extend(content.calculator_draft.sources)
    if any(ref.input_id not in allowed for ref in refs if ref.source_type != "chat"):
        raise ValueError("Agent cited an input outside this Workspace")
    keys = {entity.key for entity in content.entities}
    if len(keys) != len(content.entities):
        raise ValueError("Agent returned duplicate entity keys")
    for relation in (
        content.ownership
        + content.business_flows
        + content.money_flows
        + content.transactions
    ):
        if relation.source not in keys or relation.target not in keys:
            raise ValueError("Agent returned a relation with an unknown entity")


def _normalize_relation_endpoints(content: GroupPortraitContent) -> None:
    """将与实体名称精确匹配的关系端点转换成实体 key。"""
    aliases: dict[str, str] = {}
    ambiguous: set[str] = set()
    for entity in content.entities:
        for alias in (entity.key, entity.name):
            normalized = alias.strip()
            if normalized in aliases and aliases[normalized] != entity.key:
                ambiguous.add(normalized)
            else:
                aliases[normalized] = entity.key
    for alias in ambiguous:
        aliases.pop(alias, None)
    for relation in (
        content.ownership
        + content.business_flows
        + content.money_flows
        + content.transactions
    ):
        relation.source = aliases.get(relation.source.strip(), relation.source)
        relation.target = aliases.get(relation.target.strip(), relation.target)


def _calculator_missing(content: GroupPortraitContent) -> list[str]:
    """找出 Pillar Two 计算器仍缺少的字段，不把未知数值默认为零。"""
    draft = content.calculator_draft
    missing: list[str] = []
    if draft.fiscal_year is None:
        missing.append("fiscal_year")
    elif draft.fiscal_year != 2026:
        missing.append("supported_fiscal_year: 2026")
    if draft.fiscal_year is not None:
        years = {item.year for item in draft.consolidated_revenues}
        missing.extend(
            f"consolidated_revenues[{year}]"
            for year in range(draft.fiscal_year - 4, draft.fiscal_year)
            if year not in years
        )
    if not draft.entities:
        missing.append("entities")
    if not draft.jurisdictions:
        missing.append("jurisdictions")
    entity_fields = (
        "financial_accounting_net_income",
        "net_taxes_expense",
        "current_tax_expense",
        "other_income_adjustments",
        "other_covered_tax_adjustments",
        "eligible_payroll",
        "eligible_tangible_assets",
    )
    for entity in draft.entities:
        missing.extend(
            f"{entity.name}.{field}"
            for field in entity_fields
            if getattr(entity, field) is None
        )
    for jurisdiction in draft.jurisdictions:
        for field in ("additional_current_topup_tax", "domestic_topup_tax"):
            if getattr(jurisdiction, field) is None:
                missing.append(f"{jurisdiction.name}.{field}")
    if draft.entities and draft.jurisdictions:
        names = {item.name for item in draft.jurisdictions}
        missing.extend(
            f"{entity.jurisdiction}.jurisdiction"
            for entity in draft.entities
            if entity.jurisdiction not in names
        )
    if not draft.sources:
        missing.append("calculator_sources")
    if not missing:
        try:
            PillarTwoCalculationInput.model_validate(
                draft.model_dump(exclude={"sources"})
            )
        except ValidationError:
            missing.append("calculator_input_invalid")
    return sorted(set(missing))


def _public(
    session: Session, portrait: GroupPortrait, current_ids: list[str]
) -> GroupPortraitPublic:
    """把数据库记录转换为 API 响应，并计算过期状态和计算器就绪状态。"""
    content = GroupPortraitContent.model_validate(portrait.content)
    status = portrait.status
    if status in {"confirmed", "stale"}:
        active_content = fact_projection.current_content(session, portrait.workspace_id)
        active_content.missing = content.missing
        active_content.review_notes = content.review_notes
        content = active_content
        if not active_content.entities:
            status = "stale"
    if current_ids != portrait.source_input_ids:
        status = "stale"
    missing = _calculator_missing(content)
    return GroupPortraitPublic(
        id=portrait.id,
        workspace_id=portrait.workspace_id,
        status=status,
        content=content,
        source_input_ids=[uuid.UUID(item) for item in portrait.source_input_ids],
        calculator_ready=status == "confirmed" and not missing,
        calculator_missing=missing,
        fact_diff=fact_projection.draft_diff(session, portrait.workspace_id, content)
        if status == "draft"
        else [],
        created_at=portrait.created_at,
        updated_at=portrait.updated_at,
        confirmed_at=portrait.confirmed_at,
    )


def get(
    *, session: Session, workspace_id: uuid.UUID, owner_id: uuid.UUID
) -> GroupPortraitPublic:
    """检查 Workspace 归属后读取画像，并与当前资料比较是否过期。"""
    items = input_service.list_inputs(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    portrait = repository.get_by_workspace(session=session, workspace_id=workspace_id)
    if portrait is None:
        raise PortraitNotFoundError
    return _public(session, portrait, _input_ids(items))


def generate(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    owner_id: uuid.UUID,
    reextract: bool = False,
) -> GroupPortraitPublic:
    """生成画像草稿。

    先验证资料属于当前用户的 Workspace，再让 Agent 逐份解析；校验来源后保存结果。
    """
    items = input_service.list_inputs(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    if not items:
        raise ValueError("Add Workspace inputs before generating a portrait")
    for item in items:
        if item.kind == "file" and not (item.filename or "").lower().endswith(
            (".pdf", ".txt")
        ):
            raise ValueError("Only PDF and UTF-8 TXT files are supported")
    ids = _input_ids(items)
    pending = [
        item for item in items if reextract or item.extracted_with != EXTRACTOR_VERSION
    ]
    if not pending:
        raise ValueError("No new inputs; request reextract to process existing files")
    pending_ids = _input_ids(pending)
    context = PortraitContext(
        owner_id, workspace_id, frozenset(item.id for item in pending)
    )
    with ExitStack() as stack:
        saver = stack.enter_context(PostgresSaver.from_conn_string(_connection_url()))
        store = stack.enter_context(PostgresStore.from_conn_string(_connection_url()))
        saver.setup()
        store.setup()
        thread_id = _thread_id(owner_id, workspace_id)
        # 每次重新分析清空旧消息；已确认事实通过 Store 独立复用。
        saver.delete_thread(thread_id)
        prompt = "请依次调用工具解析这些 input_id：" + ", ".join(pending_ids)
        prompt += "。已有确认事实请通过 read_workspace_memory 读取；只提出本次资料支持的候选事实。"
        agent = make_agent(checkpointer=saver, store=store)
        result = agent.invoke(
            {"messages": [{"role": "user", "content": prompt}]},
            {"configurable": {"thread_id": thread_id}, "recursion_limit": 30},
            context=context,
        )
    content = GroupPortraitContent.model_validate(result["structured_response"])
    _normalize_relation_endpoints(content)
    called_ids = {
        str(call.get("args", {}).get("input_id"))
        for message in result["messages"]
        for call in getattr(message, "tool_calls", [])
        if call.get("name") == "parse_workspace_input"
    }
    if not set(pending_ids).issubset(called_ids):
        raise ValueError("Agent did not parse every Workspace input")
    _check_sources(content, {item.id for item in pending})
    portrait = repository.get_by_workspace(session=session, workspace_id=workspace_id)
    if portrait is None:
        portrait = GroupPortrait(workspace_id=workspace_id)
    for conflict in fact_repository.conflicts(session, workspace_id):
        if conflict.status == "conflict":
            conflict.status = "obsolete"
            conflict.resolved_at = get_datetime_utc()
            session.add(conflict)
    portrait.content = content.model_dump(mode="json")
    portrait.source_input_ids = ids
    portrait.status = "draft"
    portrait.confirmed_at = None
    portrait.updated_at = get_datetime_utc()
    for item in pending:
        item.extracted_with = EXTRACTOR_VERSION
        session.add(item)
    return _public(session, repository.save(session=session, portrait=portrait), ids)


def confirm(
    *, session: Session, workspace_id: uuid.UUID, owner_id: uuid.UUID
) -> GroupPortraitPublic:
    """确认未过期的画像。

    资料 ID 必须与生成草稿时一致；确认后的事实写入 Store，供以后分析复用。
    """
    items = input_service.list_inputs(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    portrait = repository.get_by_workspace(session=session, workspace_id=workspace_id)
    if portrait is None:
        raise PortraitNotFoundError
    ids = _input_ids(items)
    if ids != portrait.source_input_ids:
        raise PortraitStaleError
    content = GroupPortraitContent.model_validate(portrait.content)
    content = fact_projection.confirm_content(
        session=session, workspace_id=workspace_id, content=content
    )
    portrait.content = content.model_dump(mode="json")
    portrait.status = "confirmed"
    portrait.confirmed_at = get_datetime_utc()
    portrait.updated_at = portrait.confirmed_at
    saved = repository.save(session=session, portrait=portrait)
    with PostgresStore.from_conn_string(_connection_url()) as store:
        store.setup()
        # Store 只缓存当次确认的快照；事实表始终是当前值来源。
        store.put(
            _namespace(owner_id, workspace_id),
            "confirmed",
            {
                "source_input_ids": ids,
                "content": content.model_dump(
                    mode="json", exclude={"calculator_draft"}
                ),
            },
        )
    return _public(session, saved, ids)


def review(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    owner_id: uuid.UUID,
    changes: GroupPortraitReviewUpdate,
) -> GroupPortraitPublic:
    """保存用户核对后的居民地和计算字段，并把画像重新设为待确认。"""
    items = input_service.list_inputs(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    portrait = repository.get_by_workspace(session=session, workspace_id=workspace_id)
    if portrait is None:
        raise PortraitNotFoundError
    ids = _input_ids(items)
    if ids != portrait.source_input_ids:
        raise PortraitStaleError
    content = (
        fact_projection.current_content(session, workspace_id)
        if portrait.status == "confirmed"
        else GroupPortraitContent.model_validate(portrait.content)
    )
    previous = content.model_copy(deep=True)
    keys = {entity.key for entity in content.entities}
    if set(changes.tax_residences) != keys:
        raise ValueError("Tax residence keys must match portrait entities")
    for entity in content.entities:
        value = changes.tax_residences[entity.key]
        entity.tax_residence = value.strip() if value and value.strip() else None
    content.calculator_draft = changes.calculator_draft
    content.missing = [item.strip() for item in changes.missing if item.strip()]
    content.review_notes = changes.review_notes.strip()
    if not content.review_notes:
        raise ValueError("Review notes cannot be empty")
    review_message = WorkspaceChatMessage(
        workspace_id=workspace_id, role="review", content=content.review_notes
    )
    session.add(review_message)
    session.flush()
    review_ref = SourceRef(
        source_type="chat",
        source_id=review_message.id,
        quote=content.review_notes[:500],
    )
    for before, after in zip(previous.entities, content.entities, strict=True):
        if (
            before.tax_residence != after.tax_residence
            and after.tax_residence is not None
        ):
            content.review_sources[f"entity/{after.key}/tax_residence"] = review_ref
    if previous.calculator_draft != content.calculator_draft:
        old_values = {
            key: value
            for key, value, _ in fact_projection._flatten(
                GroupPortraitContent(
                    entities=previous.entities,
                    calculator_draft=previous.calculator_draft,
                )
            )
            if key.startswith("calculator/")
        }
        for key, value, _ in fact_projection._flatten(
            GroupPortraitContent(
                entities=content.entities,
                calculator_draft=content.calculator_draft,
            )
        ):
            if key.startswith("calculator/") and old_values.get(key) != value:
                content.review_sources[key] = review_ref
    _check_sources(content, {item.id for item in items})
    if portrait.status == "confirmed":
        with PostgresStore.from_conn_string(_connection_url()) as store:
            store.setup()
            store.delete(_namespace(owner_id, workspace_id), "confirmed")
    portrait.content = content.model_dump(mode="json")
    portrait.status = "draft"
    portrait.confirmed_at = None
    portrait.updated_at = get_datetime_utc()
    return _public(session, repository.save(session=session, portrait=portrait), ids)


def get_calculation_input(
    *, session: Session, workspace_id: uuid.UUID, owner_id: uuid.UUID
) -> PillarTwoCalculationInput:
    """只从已确认、未过期且字段齐全的画像取得计算器输入。"""
    portrait = get(session=session, workspace_id=workspace_id, owner_id=owner_id)
    if not portrait.calculator_ready:
        raise PortraitNotReadyError(portrait.calculator_missing)
    return PillarTwoCalculationInput.model_validate(
        portrait.content.calculator_draft.model_dump(exclude={"sources"})
    )


def cleanup(*, owner_id: uuid.UUID, workspace_id: uuid.UUID) -> None:
    """清理这个 Workspace 的 Agent 数据。

    Saver 中的运行检查点和 Store 中的事实记忆在此删除；画像表由外键级联删除。
    """
    with PostgresSaver.from_conn_string(_connection_url()) as saver:
        saver.setup()
        saver.delete_thread(_thread_id(owner_id, workspace_id))
    with PostgresStore.from_conn_string(_connection_url()) as store:
        store.setup()
        store.delete(_namespace(owner_id, workspace_id), "confirmed")
