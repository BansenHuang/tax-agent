import json
import uuid

from langchain_deepseek import ChatDeepSeek
from sqlmodel import Session

from app.core.config import settings
from app.models import (
    GroupPortrait,
    WorkspaceChatAction,
    WorkspaceChatMessage,
    get_datetime_utc,
)
from app.repositories import group_portrait as portrait_repository
from app.repositories import workspace_chat as repository
from app.schemas.analysis import GenerateAnalysisRequest
from app.schemas.workspace_chat import (
    ChatActionPublic,
    ChatIntent,
    ChatMessagePublic,
    ChatResponse,
)
from app.services import (
    analysis,
    fact,
    group_portrait,
    pillar_two,
    workspace,
    workspace_flow,
)


def list_messages(*, session: Session, workspace_id: uuid.UUID, owner_id: uuid.UUID):
    """仅返回当前用户项目中的聊天消息。"""
    workspace.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    return repository.list_messages(session, workspace_id)


def list_pending_actions(
    *, session: Session, workspace_id: uuid.UUID, owner_id: uuid.UUID
):
    """仅返回当前用户项目中尚未确认的操作。"""
    workspace.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    return repository.pending_actions(session, workspace_id)


def _assistant_message(session: Session, workspace_id: uuid.UUID, content: str):
    """保存 Agent 的答复，保证刷新后仍能查看。"""
    message = WorkspaceChatMessage(
        workspace_id=workspace_id, role="assistant", content=content
    )
    session.add(message)
    session.flush()
    return message


def ask(
    *, session: Session, workspace_id: uuid.UUID, owner_id: uuid.UUID, content: str
) -> ChatResponse:
    """解释意图并生成事实变更预览；此步骤绝不写入事实。"""
    workspace.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    user_message = WorkspaceChatMessage(
        workspace_id=workspace_id, role="user", content=content.strip()
    )
    session.add(user_message)
    session.flush()
    if content.strip() in {"开始分析", "继续分析"}:
        session.commit()
        state = workspace_flow.continue_flow(
            session=session, workspace_id=workspace_id, owner_id=owner_id
        )
        reply = _assistant_message(session, workspace_id, state.message)
        session.commit()
        session.refresh(reply)
        return ChatResponse(
            message=ChatMessagePublic.model_validate(reply, from_attributes=True),
            action=None,
        )
    if not settings.DEEPSEEK_API_KEY:
        raise RuntimeError("DEEPSEEK_API_KEY is not configured")
    values = fact.current_values(session, workspace_id)
    results = [
        {"kind": row.kind, "status": row.status, "content": row.content}
        for row in analysis.list_results(
            session=session, workspace_id=workspace_id, owner_id=owner_id
        )
        if row.status in {"confirmed", "completed"}
    ]
    model = ChatDeepSeek(
        model="deepseek-chat",
        api_key=settings.DEEPSEEK_API_KEY,
        temperature=0,
        max_retries=1,
    ).with_structured_output(ChatIntent, method="json_mode")
    intent = ChatIntent.model_validate(
        model.invoke(
            [
                (
                    "system",
                    "你是 Workspace 税务助手。只能使用给出的当前已确认事实与结果回答。"
                    "用户纠正或补充单个字段时，返回 fact_change 和已识别实体或实例的稳定 fact_key；字段原来缺失也可提出。不能编造实体 ID、实例 ID 或数值。"
                    "无法唯一对应字段时回答需要用户指明对象，不要猜测。"
                    "用户要求继续整条分析链路时返回 run，operation 为 workflow；要求重新运行指定画像、法律、Pillar Two、判例、风险或方案时返回对应 operation。任何写入都需要用户再次确认。"
                    "资料中若无依据，说明未知。只输出符合 JSON Schema 的 JSON。Schema: "
                    + json.dumps(ChatIntent.model_json_schema(), ensure_ascii=False),
                ),
                (
                    "human",
                    "当前事实："
                    + json.dumps(values, ensure_ascii=False)
                    + "\n已确认结果："
                    + json.dumps(results, ensure_ascii=False)[:30000]
                    + "\n用户消息："
                    + content,
                ),
            ]
        )
    )
    action = None
    answer = intent.answer.strip()
    if intent.kind == "fact_change":
        key = intent.fact_key or ""
        fact.validate_key(key)
        if not fact.can_supplement_key(key, values):
            answer = "未找到唯一的现有实体或交易，请指出对象或先重新提取资料。"
        elif key in values and values[key] == intent.value:
            answer = "当前字段已经是这个值，无需覆盖。"
        else:
            fact._validate_value(key, intent.value)
            preview = {"fact_key": key, "old": values.get(key), "new": intent.value}
            action = WorkspaceChatAction(
                workspace_id=workspace_id,
                message_id=user_message.id,
                kind="fact_change",
                payload={"fact_key": key, "value": intent.value},
                preview=preview,
                base_version=json.dumps(
                    values.get(key), ensure_ascii=False, sort_keys=True
                ),
            )
            session.add(action)
            answer = "请核对字段、旧值和新值；确认后才会覆盖当前事实并使下游结果过期。"
    elif intent.kind == "run" and intent.operation:
        action = WorkspaceChatAction(
            workspace_id=workspace_id,
            message_id=user_message.id,
            kind="run",
            payload={"operation": intent.operation},
            preview={"operation": intent.operation},
        )
        session.add(action)
        answer = "请确认要运行的模块。"
    reply = _assistant_message(session, workspace_id, answer or "请补充具体问题。")
    session.commit()
    session.refresh(reply)
    if action:
        session.refresh(action)
    return ChatResponse(
        message=ChatMessagePublic.model_validate(reply, from_attributes=True),
        action=ChatActionPublic.model_validate(action, from_attributes=True)
        if action
        else None,
    )


def confirm_action(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    owner_id: uuid.UUID,
    action_id: uuid.UUID,
) -> ChatResponse:
    """用户明确确认预览后才执行 Service 写入。"""
    workspace.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    action = repository.get_action(session, action_id)
    if action is None or action.workspace_id != workspace_id:
        raise ValueError("Action not found")
    if action.status != "proposed":
        raise ValueError("Action has already been handled")
    if action.kind == "fact_change":
        key = action.payload["fact_key"]
        values = fact.current_values(session, workspace_id)
        if (
            not fact.can_supplement_key(key, values)
            or json.dumps(values.get(key), ensure_ascii=False, sort_keys=True)
            != action.base_version
        ):
            raise ValueError("Fact changed since preview; create a new proposal")
        source = session.get(WorkspaceChatMessage, action.message_id)
        if source is None:
            raise ValueError("Source message is missing")
        fact.confirm_value(
            session=session,
            workspace_id=workspace_id,
            fact_key=key,
            value=action.payload["value"],
            source_type_name="chat",
            source_id=source.id,
            quote=source.content[:500],
            commit=False,
        )
        portrait: GroupPortrait | None = portrait_repository.get_by_workspace(
            session=session, workspace_id=workspace_id
        )
        if portrait:
            portrait.updated_at = get_datetime_utc()
            session.add(portrait)
        text = "事实已更新；依赖旧值的结果已标记过期。"
    elif action.kind == "run":
        operation = action.payload["operation"]
        if operation == "workflow":
            state = workspace_flow.continue_flow(
                session=session, workspace_id=workspace_id, owner_id=owner_id
            )
            text = state.message
        elif operation == "group_portrait":
            group_portrait.generate(
                session=session,
                workspace_id=workspace_id,
                owner_id=owner_id,
                reextract=True,
            )
        elif operation == "pillar_two":
            calculation_in = group_portrait.get_calculation_input(
                session=session, workspace_id=workspace_id, owner_id=owner_id
            )
            result = pillar_two.calculate(calculation_in)
            portrait = group_portrait.get(
                session=session, workspace_id=workspace_id, owner_id=owner_id
            )
            analysis.save_pillar_two(
                session=session,
                workspace_id=workspace_id,
                owner_id=owner_id,
                data=calculation_in,
                result=result,
                portrait_updated_at=portrait.updated_at.isoformat(),
            )
        elif operation in {"law", "case", "risk", "proposal"}:
            analysis.generate(
                session=session,
                workspace_id=workspace_id,
                owner_id=owner_id,
                kind=operation,
                request=GenerateAnalysisRequest(),
            )
        else:
            raise ValueError("Unsupported operation")
        if operation != "workflow":
            text = "模块已运行，请查看结果。"
    else:
        raise ValueError("Unsupported action")
    action.status = "completed"
    action.completed_at = get_datetime_utc()
    session.add(action)
    reply = _assistant_message(session, workspace_id, text)
    session.commit()
    session.refresh(reply)
    return ChatResponse(
        message=ChatMessagePublic.model_validate(reply, from_attributes=True),
        action=ChatActionPublic.model_validate(action, from_attributes=True),
    )


def cancel_action(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    owner_id: uuid.UUID,
    action_id: uuid.UUID,
) -> ChatResponse:
    """舍弃候选写入，保留审计记录。"""
    workspace.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    action = repository.get_action(session, action_id)
    if (
        action is None
        or action.workspace_id != workspace_id
        or action.status != "proposed"
    ):
        raise ValueError("Pending action not found")
    action.status = "dismissed"
    action.completed_at = get_datetime_utc()
    session.add(action)
    reply = _assistant_message(session, workspace_id, "已舍弃本次修改。")
    session.commit()
    session.refresh(reply)
    return ChatResponse(
        message=ChatMessagePublic.model_validate(reply, from_attributes=True),
        action=ChatActionPublic.model_validate(action, from_attributes=True),
    )
