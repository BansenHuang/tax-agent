import uuid

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, SessionDep
from app.schemas.workspace_flow import WorkspaceFlowPublic
from app.services import workspace as workspace_service
from app.services import workspace_flow

router = APIRouter(
    prefix="/workspaces/{workspace_id}/assistant", tags=["workspace-assistant"]
)


def _error(error: Exception) -> HTTPException:
    """将归属和并发冲突转换成明确的 HTTP 状态。"""
    if isinstance(error, workspace_service.WorkspaceNotFoundError):
        return HTTPException(status_code=404, detail="Workspace not found")
    if isinstance(error, workspace_service.WorkspaceAccessDeniedError):
        return HTTPException(status_code=403, detail="Not enough permissions")
    return HTTPException(status_code=409, detail="This Workspace is already running")


@router.get("/state", response_model=WorkspaceFlowPublic)
def read_assistant_state(
    session: SessionDep, current_user: CurrentUser, workspace_id: uuid.UUID
) -> WorkspaceFlowPublic:
    """返回下一步指引，不调用模型。"""
    try:
        return workspace_flow.get_state(
            session=session, workspace_id=workspace_id, owner_id=current_user.id
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
    ) as error:
        raise _error(error) from error


@router.post("/continue", response_model=WorkspaceFlowPublic)
def continue_assistant(
    session: SessionDep, current_user: CurrentUser, workspace_id: uuid.UUID
) -> WorkspaceFlowPublic:
    """用户显式推进当前 Workspace 的 Golden Demo 流程。"""
    try:
        return workspace_flow.continue_flow(
            session=session, workspace_id=workspace_id, owner_id=current_user.id
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
        workspace_flow.FlowBusyError,
    ) as error:
        raise _error(error) from error
