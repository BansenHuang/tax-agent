import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException

from app.api.deps import CurrentUser, SessionDep
from app.schemas.analysis import (
    AnalysisPublic,
    AnalysisReviewUpdate,
    GenerateAnalysisRequest,
    KnowledgeDocumentPublic,
    ScenarioRequest,
    TaxCalculationRequest,
)
from app.services import analysis as service
from app.services import knowledge
from app.services import workspace as workspace_service

router = APIRouter(tags=["analyses"])


def _http_error(error: Exception) -> HTTPException:
    """将分析业务异常转换为 API 状态码。"""
    if isinstance(error, workspace_service.WorkspaceNotFoundError):
        return HTTPException(status_code=404, detail="Workspace not found")
    if isinstance(error, workspace_service.WorkspaceAccessDeniedError):
        return HTTPException(status_code=403, detail="Not enough permissions")
    if isinstance(error, service.MissingPrerequisiteError):
        return HTTPException(
            status_code=409,
            detail={"status": "pending", "missing": error.missing},
        )
    if isinstance(error, service.StaleResultError):
        return HTTPException(status_code=409, detail={"status": "stale"})
    if isinstance(error, ValueError):
        return HTTPException(status_code=422, detail=str(error))
    return HTTPException(status_code=500, detail="Analysis failed")


@router.get("/knowledge/documents", response_model=list[KnowledgeDocumentPublic])
def list_knowledge_documents(
    session: SessionDep,
    _current_user: CurrentUser,
    kind: str | None = None,
    jurisdiction: str | None = None,
    q: str | None = None,
) -> list[KnowledgeDocumentPublic]:
    """列出可供当前用户选择的共享法律和判例资料。"""
    return knowledge.list_documents(
        session=session, kind=kind, jurisdiction=jurisdiction, query=q
    )


@router.get("/workspaces/{workspace_id}/analyses", response_model=list[AnalysisPublic])
def list_analyses(
    session: SessionDep, current_user: CurrentUser, workspace_id: uuid.UUID
) -> list[AnalysisPublic]:
    """读取当前 Workspace 已保存的各模块结果。"""
    try:
        return service.list_results(
            session=session, workspace_id=workspace_id, owner_id=current_user.id
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
    ) as error:
        raise _http_error(error) from error


@router.get(
    "/workspaces/{workspace_id}/analyses/{analysis_id}", response_model=AnalysisPublic
)
def read_analysis(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    analysis_id: uuid.UUID,
) -> AnalysisPublic:
    """读取一条分析结果及其过期状态。"""
    try:
        return service.get_result(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            analysis_id=analysis_id,
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
        ValueError,
    ) as error:
        raise _http_error(error) from error


@router.post(
    "/workspaces/{workspace_id}/analyses/{kind}/generate", response_model=AnalysisPublic
)
def generate_analysis(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    kind: Literal["law", "case", "risk", "proposal"],
    request: GenerateAnalysisRequest,
) -> AnalysisPublic:
    """按业务类型生成一条需要人工确认的分析草稿。"""
    try:
        return service.generate(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            kind=kind,
            request=request,
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
        ValueError,
    ) as error:
        raise _http_error(error) from error


@router.post(
    "/workspaces/{workspace_id}/analyses/{analysis_id}/confirm",
    response_model=AnalysisPublic,
)
def confirm_analysis(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    analysis_id: uuid.UUID,
) -> AnalysisPublic:
    """确认分析草稿，允许下游模块读取。"""
    try:
        return service.confirm(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            analysis_id=analysis_id,
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
        ValueError,
    ) as error:
        raise _http_error(error) from error


@router.put(
    "/workspaces/{workspace_id}/analyses/{analysis_id}/review",
    response_model=AnalysisPublic,
)
def review_analysis(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    analysis_id: uuid.UUID,
    changes: AnalysisReviewUpdate,
) -> AnalysisPublic:
    """编辑当前草稿叙述与缺失项，保留法律规则和引用原文。"""
    try:
        return service.review(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            analysis_id=analysis_id,
            changes=changes,
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
        ValueError,
    ) as error:
        raise _http_error(error) from error


def calculate_transaction(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    request: TaxCalculationRequest,
) -> AnalysisPublic:
    """依据已确认法条税率计算一笔交易税额并保存。"""
    try:
        return service.calculate_transaction(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            request=request,
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
        ValueError,
    ) as error:
        raise _http_error(error) from error


@router.post("/workspaces/{workspace_id}/scenarios", response_model=AnalysisPublic)
def create_scenario(
    session: SessionDep,
    current_user: CurrentUser,
    workspace_id: uuid.UUID,
    request: ScenarioRequest,
) -> AnalysisPublic:
    """调整一项数值并保存前后测算结果。"""
    try:
        return service.scenario(
            session=session,
            workspace_id=workspace_id,
            owner_id=current_user.id,
            request=request,
        )
    except (
        workspace_service.WorkspaceNotFoundError,
        workspace_service.WorkspaceAccessDeniedError,
        ValueError,
    ) as error:
        raise _http_error(error) from error
