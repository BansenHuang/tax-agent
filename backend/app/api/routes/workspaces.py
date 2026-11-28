import uuid

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUser, SessionDep
from app.models import (
    Message,
    WorkspaceCreate,
    WorkspacePublic,
    WorkspacesPublic,
    WorkspaceUpdate,
)
from app.services import workspace as service

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _get_owned_workspace(
    *, session: SessionDep, workspace_id: uuid.UUID, owner_id: uuid.UUID
):
    # 统一把业务层的资源错误转换成 HTTP 状态码。
    try:
        return service.get_workspace(
            session=session, workspace_id=workspace_id, owner_id=owner_id
        )
    except service.WorkspaceNotFoundError:
        raise HTTPException(status_code=404, detail="Workspace not found") from None
    except service.WorkspaceAccessDeniedError:
        raise HTTPException(status_code=403, detail="Not enough permissions") from None


@router.get("/", response_model=WorkspacesPublic)
def read_workspaces(
    session: SessionDep, current_user: CurrentUser, skip: int = 0, limit: int = 100
) -> WorkspacesPublic:
    data, count = service.list_workspaces(
        session=session, owner_id=current_user.id, skip=skip, limit=limit
    )
    return WorkspacesPublic(
        data=[WorkspacePublic.model_validate(workspace) for workspace in data],
        count=count,
    )


@router.post("/", response_model=WorkspacePublic, status_code=status.HTTP_201_CREATED)
def create_workspace(
    *, session: SessionDep, current_user: CurrentUser, workspace_in: WorkspaceCreate
) -> WorkspacePublic:
    workspace = service.create_workspace(
        session=session, workspace_in=workspace_in, owner_id=current_user.id
    )
    return WorkspacePublic.model_validate(workspace)


@router.get("/{workspace_id}", response_model=WorkspacePublic)
def read_workspace(
    session: SessionDep, current_user: CurrentUser, workspace_id: uuid.UUID
) -> WorkspacePublic:
    workspace = _get_owned_workspace(
        session=session, workspace_id=workspace_id, owner_id=current_user.id
    )
    return WorkspacePublic.model_validate(workspace)


@router.put("/{workspace_id}", response_model=WorkspacePublic)
def update_workspace(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    workspace_in: WorkspaceUpdate,
) -> WorkspacePublic:
    _get_owned_workspace(
        session=session, workspace_id=workspace_id, owner_id=current_user.id
    )
    workspace = service.update_workspace(
        session=session,
        workspace_id=workspace_id,
        owner_id=current_user.id,
        workspace_in=workspace_in,
    )
    return WorkspacePublic.model_validate(workspace)


@router.delete("/{workspace_id}", response_model=Message)
def delete_workspace(
    session: SessionDep, current_user: CurrentUser, workspace_id: uuid.UUID
) -> Message:
    _get_owned_workspace(
        session=session, workspace_id=workspace_id, owner_id=current_user.id
    )
    service.delete_workspace(
        session=session, workspace_id=workspace_id, owner_id=current_user.id
    )
    return Message(message="Workspace deleted successfully")
