import uuid

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, SessionDep
from app.schemas.pillar_two import PillarTwoCalculationInput, PillarTwoCalculationResult
from app.services import analysis as analysis_service
from app.services import group_portrait as portrait_service
from app.services import pillar_two as service
from app.services import workspace as workspace_service

router = APIRouter(prefix="/workspaces/{workspace_id}/pillar-two", tags=["pillar-two"])


@router.post("/calculate", response_model=PillarTwoCalculationResult)
def calculate_pillar_two(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    calculation_in: PillarTwoCalculationInput,
) -> PillarTwoCalculationResult:
    # 沿用 Workspace 的归属检查，计算本身不写入数据库。
    try:
        workspace_service.get_workspace(
            session=session, workspace_id=workspace_id, owner_id=current_user.id
        )
    except workspace_service.WorkspaceNotFoundError:
        raise HTTPException(status_code=404, detail="Workspace not found") from None
    except workspace_service.WorkspaceAccessDeniedError:
        raise HTTPException(status_code=403, detail="Not enough permissions") from None
    result = service.calculate(calculation_in)
    return result


@router.post("/calculate-from-portrait", response_model=PillarTwoCalculationResult)
def calculate_from_portrait(
    session: SessionDep, current_user: CurrentUser, workspace_id: uuid.UUID
) -> PillarTwoCalculationResult:
    """读取已确认且完整的画像输入，调用现有 Pillar Two 计算器。"""
    try:
        calculation_in = portrait_service.get_calculation_input(
            session=session, workspace_id=workspace_id, owner_id=current_user.id
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        portrait_service.PortraitNotFoundError,
    ):
        raise HTTPException(status_code=404, detail="Portrait not found") from None
    except workspace_service.WorkspaceAccessDeniedError:
        raise HTTPException(status_code=403, detail="Not enough permissions") from None
    except portrait_service.PortraitNotReadyError as error:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Confirm and complete the portrait first",
                "missing": error.missing,
            },
        ) from error
    result = service.calculate(calculation_in)
    portrait = portrait_service.get(
        session=session, workspace_id=workspace_id, owner_id=current_user.id
    )
    analysis_service.save_pillar_two(
        session=session,
        workspace_id=workspace_id,
        owner_id=current_user.id,
        data=calculation_in,
        result=result,
        portrait_updated_at=portrait.updated_at.isoformat(),
    )
    return result
