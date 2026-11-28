import uuid

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, SessionDep
from app.schemas.group_portrait import GroupPortraitPublic, GroupPortraitReviewUpdate
from app.services import group_portrait as service
from app.services import workspace as workspace_service

router = APIRouter(
    prefix="/workspaces/{workspace_id}/group-portrait", tags=["group-portrait"]
)


def _error(error: Exception) -> HTTPException:
    """把 service 层的业务异常转换为对应的 HTTP 错误。"""
    if isinstance(
        error, workspace_service.WorkspaceNotFoundError | service.PortraitNotFoundError
    ):
        return HTTPException(status_code=404, detail="Not found")
    if isinstance(error, workspace_service.WorkspaceAccessDeniedError):
        return HTTPException(status_code=403, detail="Not enough permissions")
    if isinstance(error, service.PortraitStaleError):
        return HTTPException(
            status_code=409, detail="Inputs changed; regenerate the portrait"
        )
    return HTTPException(status_code=422, detail=str(error))


@router.get("", response_model=GroupPortraitPublic)
def read_group_portrait(
    session: SessionDep, current_user: CurrentUser, workspace_id: uuid.UUID
) -> GroupPortraitPublic:
    """返回当前登录用户指定 Workspace 的集团画像。"""
    try:
        return service.get(
            session=session, workspace_id=workspace_id, owner_id=current_user.id
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
        service.PortraitNotFoundError,
    ) as error:
        raise _error(error) from error


@router.post("/generate", response_model=GroupPortraitPublic)
def generate_group_portrait(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    reextract: bool = False,
) -> GroupPortraitPublic:
    """根据当前 Workspace 的全部资料生成新的待确认画像。"""
    try:
        return service.generate(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            reextract=reextract,
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
        ValueError,
    ) as error:
        raise _error(error) from error


@router.post("/confirm", response_model=GroupPortraitPublic)
def confirm_group_portrait(
    session: SessionDep, current_user: CurrentUser, workspace_id: uuid.UUID
) -> GroupPortraitPublic:
    """确认当前画像；资料已经变化时要求先重新生成。"""
    try:
        return service.confirm(
            session=session, workspace_id=workspace_id, owner_id=current_user.id
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
        service.PortraitNotFoundError,
        service.PortraitStaleError,
    ) as error:
        raise _error(error) from error


@router.put("/review", response_model=GroupPortraitPublic)
def review_group_portrait(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    changes: GroupPortraitReviewUpdate,
) -> GroupPortraitPublic:
    """保存用户核对的居民地、计算字段和修订依据。"""
    try:
        return service.review(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            changes=changes,
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
        service.PortraitNotFoundError,
        service.PortraitStaleError,
        ValueError,
    ) as error:
        raise _error(error) from error
