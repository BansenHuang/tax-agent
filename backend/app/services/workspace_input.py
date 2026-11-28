import uuid

from sqlmodel import Session

from app.models import WorkspaceInput, WorkspaceTextCreate
from app.repositories import file_storage
from app.repositories import workspace_input as repository
from app.services import workspace as workspace_service

MAX_FILE_BYTES = 10 * 1024 * 1024


class InputNotFoundError(Exception):
    pass


class FileTooLargeError(Exception):
    pass


def list_inputs(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    owner_id: uuid.UUID,
    include_archived: bool = False,
) -> list[WorkspaceInput]:
    """只读取当前 Workspace 的有效输入，审计时可包含归档资料。"""
    workspace_service.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    return repository.list_by_workspace(
        session=session, workspace_id=workspace_id, include_archived=include_archived
    )


def get_input(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    owner_id: uuid.UUID,
    input_id: uuid.UUID,
) -> WorkspaceInput:
    """按归属读取输入，包括已归档的审计来源。"""
    workspace_service.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    item = repository.get_by_id(session=session, input_id=input_id)
    if item is None or item.workspace_id != workspace_id:
        raise InputNotFoundError
    return item


def create_text(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    owner_id: uuid.UUID,
    text_in: WorkspaceTextCreate,
) -> WorkspaceInput:
    workspace_service.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    workspace_input = WorkspaceInput(
        workspace_id=workspace_id, kind="text", content=text_in.content
    )
    repository.add(session=session, workspace_input=workspace_input)
    session.commit()
    session.refresh(workspace_input)
    return workspace_input


def create_file(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    owner_id: uuid.UUID,
    filename: str,
    content_type: str | None,
    data: bytes,
) -> WorkspaceInput:
    workspace_service.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    if not data or len(data) > MAX_FILE_BYTES:
        raise FileTooLargeError
    workspace_input = WorkspaceInput(
        workspace_id=workspace_id,
        kind="file",
        filename=filename[:255],
        content_type=(content_type or "application/octet-stream")[:255],
        size_bytes=len(data),
    )
    storage_key = file_storage.make_storage_key(
        owner_id=owner_id, workspace_id=workspace_id, input_id=workspace_input.id
    )
    workspace_input.storage_key = storage_key
    # 数据库提交失败时清理刚写入的文件，避免留下孤立文件。
    try:
        file_storage.write(storage_key, data)
        repository.add(session=session, workspace_input=workspace_input)
        session.commit()
    except Exception:
        session.rollback()
        file_storage.delete(storage_key)
        raise
    session.refresh(workspace_input)
    return workspace_input


def get_file(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    owner_id: uuid.UUID,
    input_id: uuid.UUID,
) -> tuple[WorkspaceInput, bytes]:
    workspace_service.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    workspace_input = repository.get_by_id(session=session, input_id=input_id)
    if (
        workspace_input is None
        or workspace_input.workspace_id != workspace_id
        or workspace_input.kind != "file"
    ):
        raise InputNotFoundError
    if workspace_input.storage_key is None:
        raise InputNotFoundError
    return workspace_input, file_storage.read(workspace_input.storage_key)
