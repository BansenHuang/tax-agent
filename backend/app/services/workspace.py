import uuid

from sqlmodel import Session

from app.models import Workspace, WorkspaceCreate, WorkspaceUpdate, get_datetime_utc
from app.repositories import file_storage
from app.repositories import workspace as repository


class WorkspaceNotFoundError(Exception):
    pass


class WorkspaceAccessDeniedError(Exception):
    pass


def list_workspaces(
    *, session: Session, owner_id: uuid.UUID, skip: int = 0, limit: int = 100
) -> tuple[list[Workspace], int]:
    data = repository.list_by_owner(
        session=session, owner_id=owner_id, skip=skip, limit=limit
    )
    count = repository.count_by_owner(session=session, owner_id=owner_id)
    return data, count


def get_workspace(
    *, session: Session, workspace_id: uuid.UUID, owner_id: uuid.UUID
) -> Workspace:
    workspace = repository.get_by_id(session=session, workspace_id=workspace_id)
    if workspace is None:
        raise WorkspaceNotFoundError
    if workspace.owner_id != owner_id:
        raise WorkspaceAccessDeniedError
    return workspace


def create_workspace(
    *, session: Session, workspace_in: WorkspaceCreate, owner_id: uuid.UUID
) -> Workspace:
    # owner_id 只从登录用户取得，不能接受客户端提供的归属。
    workspace = Workspace.model_validate(workspace_in, update={"owner_id": owner_id})
    repository.add(session=session, workspace=workspace)
    session.commit()
    session.refresh(workspace)
    return workspace


def update_workspace(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    owner_id: uuid.UUID,
    workspace_in: WorkspaceUpdate,
) -> Workspace:
    workspace = get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    changes = workspace_in.model_dump(exclude_unset=True)
    if changes:
        workspace.sqlmodel_update(changes)
        workspace.updated_at = get_datetime_utc()
        repository.add(session=session, workspace=workspace)
        session.commit()
        session.refresh(workspace)
    return workspace


def delete_workspace(
    *, session: Session, workspace_id: uuid.UUID, owner_id: uuid.UUID
) -> None:
    """删除 Workspace，并清理对应的本地文件和 Agent 记忆。"""
    from app.services import group_portrait as portrait_service
    from app.services import workspace_flow

    workspace = get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    repository.delete(session=session, workspace=workspace)
    session.commit()
    file_storage.delete_workspace(owner_id=owner_id, workspace_id=workspace_id)
    portrait_service.cleanup(owner_id=owner_id, workspace_id=workspace_id)
    workspace_flow.cleanup(owner_id=owner_id, workspace_id=workspace_id)


def list_workspace_ids(*, session: Session, owner_id: uuid.UUID) -> list[uuid.UUID]:
    """在删除用户前取得其 Workspace ID，以便随后逐个清理记忆。"""
    return repository.list_ids_by_owner(session=session, owner_id=owner_id)


def cleanup_user_files(*, owner_id: uuid.UUID, workspace_ids: list[uuid.UUID]) -> None:
    """删除用户的本地资料，并清理其所有 Workspace 的 Agent 记忆。"""
    from app.services import group_portrait as portrait_service
    from app.services import workspace_flow

    file_storage.delete_user(owner_id=owner_id)
    for workspace_id in workspace_ids:
        portrait_service.cleanup(owner_id=owner_id, workspace_id=workspace_id)
        workspace_flow.cleanup(owner_id=owner_id, workspace_id=workspace_id)
