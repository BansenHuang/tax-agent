import uuid

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, SessionDep
from app.schemas.fact_conflict import FactConflictPublic, ResolveFactConflict
from app.schemas.workspace_chat import (
    ChatActionPublic,
    ChatMessagePublic,
    ChatRequest,
    ChatResponse,
    FactHistoryPublic,
)
from app.services import fact, workspace
from app.services import fact_conflict as conflict_service
from app.services import workspace_chat as service

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["workspace-chat"])


def _error(error: Exception) -> HTTPException:
    """将 Workspace 权限与候选操作错误转成 HTTP 响应。"""
    if isinstance(error, workspace.WorkspaceNotFoundError):
        return HTTPException(status_code=404, detail="Workspace not found")
    if isinstance(error, workspace.WorkspaceAccessDeniedError):
        return HTTPException(status_code=403, detail="Not enough permissions")
    return HTTPException(status_code=409, detail=str(error))


@router.get("/chat/messages", response_model=list[ChatMessagePublic])
def list_chat_messages(
    session: SessionDep, current_user: CurrentUser, workspace_id: uuid.UUID
) -> list[ChatMessagePublic]:
    """读取当前 Workspace 的持久聊天记录。"""
    try:
        messages = service.list_messages(
            session=session, workspace_id=workspace_id, owner_id=current_user.id
        )
        return [
            ChatMessagePublic.model_validate(item, from_attributes=True)
            for item in messages
        ]
    except (
        workspace.WorkspaceNotFoundError,
        workspace.WorkspaceAccessDeniedError,
    ) as error:
        raise _error(error) from error


@router.get("/chat/actions", response_model=list[ChatActionPublic])
def list_chat_actions(
    session: SessionDep, current_user: CurrentUser, workspace_id: uuid.UUID
) -> list[ChatActionPublic]:
    """读取刷新后仍待用户处理的操作预览。"""
    try:
        actions = service.list_pending_actions(
            session=session, workspace_id=workspace_id, owner_id=current_user.id
        )
        return [
            ChatActionPublic.model_validate(item, from_attributes=True)
            for item in actions
        ]
    except (
        workspace.WorkspaceNotFoundError,
        workspace.WorkspaceAccessDeniedError,
    ) as error:
        raise _error(error) from error


@router.post("/chat/messages", response_model=ChatResponse)
def create_chat_message(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    request: ChatRequest,
) -> ChatResponse:
    """发送聊天消息，可能生成待用户确认的操作预览。"""
    try:
        return service.ask(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            content=request.content,
        )
    except (
        workspace.WorkspaceNotFoundError,
        workspace.WorkspaceAccessDeniedError,
        ValueError,
    ) as error:
        raise _error(error) from error


@router.post("/chat/actions/{action_id}/confirm", response_model=ChatResponse)
def confirm_chat_action(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    action_id: uuid.UUID,
) -> ChatResponse:
    """显式确认预览后才修改事实或运行模块。"""
    try:
        return service.confirm_action(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            action_id=action_id,
        )
    except (
        workspace.WorkspaceNotFoundError,
        workspace.WorkspaceAccessDeniedError,
        ValueError,
    ) as error:
        raise _error(error) from error


@router.post("/chat/actions/{action_id}/dismiss", response_model=ChatResponse)
def dismiss_chat_action(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    action_id: uuid.UUID,
) -> ChatResponse:
    """舍弃预览中的事实变更。"""
    try:
        return service.cancel_action(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            action_id=action_id,
        )
    except (
        workspace.WorkspaceNotFoundError,
        workspace.WorkspaceAccessDeniedError,
        ValueError,
    ) as error:
        raise _error(error) from error


@router.get("/facts/{fact_key:path}/history", response_model=FactHistoryPublic)
def read_fact_history(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    fact_key: str,
) -> FactHistoryPublic:
    """查看单个稳定字段的旧值、修改时间及全部来源。"""
    try:
        workspace.get_workspace(
            session=session, workspace_id=workspace_id, owner_id=current_user.id
        )
        versions = fact.history(session, workspace_id, fact_key)
        return FactHistoryPublic(
            fact_key=fact_key,
            current=fact.current_values(session, workspace_id).get(fact_key),
            versions=versions,
        )
    except (
        workspace.WorkspaceNotFoundError,
        workspace.WorkspaceAccessDeniedError,
        ValueError,
    ) as error:
        raise _error(error) from error


@router.get("/fact-conflicts", response_model=list[FactConflictPublic])
def list_fact_conflicts(
    session: SessionDep, current_user: CurrentUser, workspace_id: uuid.UUID
) -> list[FactConflictPublic]:
    """列出不能自动匹配实例 ID 的候选事实。"""
    try:
        rows = conflict_service.list_conflicts(
            session=session, workspace_id=workspace_id, owner_id=current_user.id
        )
        return [
            FactConflictPublic.model_validate(row, from_attributes=True) for row in rows
        ]
    except (
        workspace.WorkspaceNotFoundError,
        workspace.WorkspaceAccessDeniedError,
    ) as error:
        raise _error(error) from error


@router.post("/fact-conflicts/{conflict_id}/resolve", response_model=FactConflictPublic)
def resolve_fact_conflict(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    conflict_id: uuid.UUID,
    request: ResolveFactConflict,
) -> FactConflictPublic:
    """选择已有关系或明确创建新实例，不允许含糊匹配。"""
    try:
        row = conflict_service.resolve(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            conflict_id=conflict_id,
            selected_id=request.selected_id,
            create_new=request.create_new,
        )
        return FactConflictPublic.model_validate(row, from_attributes=True)
    except (
        workspace.WorkspaceNotFoundError,
        workspace.WorkspaceAccessDeniedError,
        ValueError,
    ) as error:
        raise _error(error) from error
