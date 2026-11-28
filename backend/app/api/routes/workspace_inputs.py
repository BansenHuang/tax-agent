import uuid
from typing import Annotated, NoReturn
from urllib.parse import quote

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from fastapi.responses import Response

from app.api.deps import CurrentUser, SessionDep
from app.models import WorkspaceInputPublic, WorkspaceInputsPublic, WorkspaceTextCreate
from app.services import fact as fact_service
from app.services import workspace as workspace_service
from app.services import workspace_input as service

router = APIRouter(
    prefix="/workspaces/{workspace_id}/inputs", tags=["workspace-inputs"]
)


def _raise_http_error(error: Exception) -> NoReturn:
    # 业务异常只在路由层转换成 HTTP 错误。
    if isinstance(error, workspace_service.WorkspaceNotFoundError):
        raise HTTPException(status_code=404, detail="Workspace not found") from error
    if isinstance(error, workspace_service.WorkspaceAccessDeniedError):
        raise HTTPException(status_code=403, detail="Not enough permissions") from error
    if isinstance(error, service.InputNotFoundError):
        raise HTTPException(status_code=404, detail="Input not found") from error
    if isinstance(error, service.FileTooLargeError):
        raise HTTPException(
            status_code=413, detail="File must be between 1 byte and 10 MB"
        ) from error
    raise error


@router.get("/", response_model=WorkspaceInputsPublic)
def read_inputs(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    include_archived: bool = False,
) -> WorkspaceInputsPublic:
    """读取有效输入；审计页面可选择包含归档来源。"""
    try:
        data = service.list_inputs(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            include_archived=include_archived,
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
    ) as error:
        _raise_http_error(error)
    return WorkspaceInputsPublic(
        data=[WorkspaceInputPublic.model_validate(item) for item in data],
        count=len(data),
    )


@router.post(
    "/text", response_model=WorkspaceInputPublic, status_code=status.HTTP_201_CREATED
)
def create_text_input(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    text_in: WorkspaceTextCreate,
) -> WorkspaceInputPublic:
    try:
        item = service.create_text(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            text_in=text_in,
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
    ) as error:
        _raise_http_error(error)
    return WorkspaceInputPublic.model_validate(item)


@router.delete("/{input_id}", response_model=WorkspaceInputPublic)
def archive_input(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    input_id: uuid.UUID,
) -> WorkspaceInputPublic:
    """将资料移出当前分析并保留原件供审计。"""
    try:
        fact_service.archive_input(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            input_id=input_id,
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
    ) as error:
        _raise_http_error(error)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    item = service.get_input(
        session=session,
        workspace_id=workspace_id,
        owner_id=current_user.id,
        input_id=input_id,
    )
    return WorkspaceInputPublic.model_validate(item)


@router.post(
    "/files", response_model=WorkspaceInputPublic, status_code=status.HTTP_201_CREATED
)
def create_file_input(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    file: Annotated[UploadFile, File()],
) -> WorkspaceInputPublic:
    # 仅读取上限加一个字节，避免把超大文件完整载入内存。
    data = file.file.read(service.MAX_FILE_BYTES + 1)
    try:
        item = service.create_file(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            filename=file.filename or "uploaded-file",
            content_type=file.content_type,
            data=data,
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
        service.FileTooLargeError,
    ) as error:
        _raise_http_error(error)
    return WorkspaceInputPublic.model_validate(item)


@router.get("/{input_id}/download", response_class=Response)
def download_file_input(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    input_id: uuid.UUID,
) -> Response:
    try:
        item, data = service.get_file(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            input_id=input_id,
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
        service.InputNotFoundError,
    ) as error:
        _raise_http_error(error)
    filename = quote(item.filename or "download", safe="")
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )
