import hashlib
import uuid
from dataclasses import dataclass
from typing import TypedDict

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from sqlmodel import Session

from app.core.config import settings
from app.schemas.analysis import GenerateAnalysisRequest
from app.schemas.workspace_flow import WorkspaceFlowPublic
from app.services import (
    analysis,
    group_portrait,
    pillar_two,
    workspace,
    workspace_input,
)


class FlowBusyError(ValueError):
    """同一个 Workspace 已有一次运行中的流程。"""


class FlowState(TypedDict, total=False):
    """检查点只保存流程位置，不复制事实或分析正文。"""

    started: bool
    status: str
    step: str
    message: str


@dataclass(frozen=True)
class FlowContext:
    """在每个节点中传递已鉴权的 Workspace 和数据库会话。"""

    owner_id: uuid.UUID
    workspace_id: uuid.UUID
    session: Session


_STEPS = ("group_portrait", "law", "pillar_two", "case", "risk", "scenario", "proposal")


def _connection_url() -> str:
    """将应用数据库地址转换为 psycopg 连接地址。"""
    return str(settings.DATABASE_URL).replace(
        "postgresql+psycopg://", "postgresql://", 1
    )


def _thread_id(owner_id: uuid.UUID, workspace_id: uuid.UUID) -> str:
    """按用户和 Workspace 隔离流程检查点。"""
    return f"workspace_flow:{owner_id}:{workspace_id}"


def _lock_id(owner_id: uuid.UUID, workspace_id: uuid.UUID) -> int:
    """生成 PostgreSQL advisory lock 的有符号 64 位键。"""
    digest = hashlib.sha256(_thread_id(owner_id, workspace_id).encode()).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


def _project(context: FlowContext, started: bool) -> WorkspaceFlowPublic:
    """只依据当前数据库结果判断下一步，避免读取过期检查点正文。"""
    session, workspace_id, owner_id = (
        context.session,
        context.workspace_id,
        context.owner_id,
    )
    inputs = workspace_input.list_inputs(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    if not inputs:
        return WorkspaceFlowPublic(
            status="awaiting_input",
            step="input",
            target="inputs",
            message="先上传 PDF/TXT 或输入集团资料，然后开始分析。",
        )
    try:
        portrait = group_portrait.get(
            session=session, workspace_id=workspace_id, owner_id=owner_id
        )
    except group_portrait.PortraitNotFoundError:
        portrait = None
    if portrait is not None and portrait.status == "draft":
        return WorkspaceFlowPublic(
            status="awaiting_review",
            step="group_portrait",
            target="portrait",
            message="集团画像草稿已生成。请核对事实、来源与计算输入，再人工确认。",
        )
    if portrait is None or portrait.status != "confirmed":
        return WorkspaceFlowPublic(
            status="idle" if not started else "running",
            step="group_portrait",
            target="portrait",
            message=f"已收到 {len(inputs)} 份资料。点击开始分析，生成集团画像草稿。",
        )

    results = analysis.list_results(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    for kind in _STEPS[1:]:
        if kind == "scenario":
            # 数值敏感性分析由用户按需发起，不阻断后续方案草稿。
            continue
        current = next(
            (item for item in results if item.kind == kind and item.status != "stale"),
            None,
        )
        if (
            kind in {"law", "case", "risk", "proposal"}
            and current is not None
            and current.status == "draft"
        ):
            names = {
                "law": "税法与协定",
                "case": "判例",
                "risk": "风险诊断",
                "proposal": "A/B/C 方案",
            }
            return WorkspaceFlowPublic(
                status="awaiting_review",
                step=kind,
                target="analyses",
                review_id=current.id,
                message=f"{names[kind]}草稿已生成。请查看引用和结论，编辑摘要后人工确认。",
            )
        if current is not None and current.status == "confirmed":
            continue
        if kind == "pillar_two" and not portrait.calculator_ready:
            return WorkspaceFlowPublic(
                status="awaiting_input",
                step=kind,
                target="portrait",
                message="Pillar Two 输入还不完整。请在集团画像中核验并补充数值，再继续。",
                missing=portrait.calculator_missing,
            )
        if kind == "pillar_two" and current is not None and current.status == "draft":
            return WorkspaceFlowPublic(
                status="awaiting_input",
                step=kind,
                target="portrait",
                message="计算结果缺少必要字段；请核验画像中的计算输入。",
            )
        names = {
            "law": "税法与协定",
            "pillar_two": "Pillar Two",
            "case": "判例",
            "risk": "风险诊断",
            "proposal": "A/B/C 方案",
        }
        return WorkspaceFlowPublic(
            status="idle" if not started else "running",
            step=kind,
            target="analyses",
            message=f"已确认的上游结果可用。点击继续，生成{names[kind]}结果。",
        )
    return WorkspaceFlowPublic(
        status="completed",
        step="done",
        target="analyses",
        message="A/B/C 方案已确认，当前分析链路完成。",
    )


def _resolve(state: FlowState, runtime: Runtime[FlowContext]) -> FlowState:
    """每次推进前重读数据库，确认结果可直接复用。"""
    view = _project(runtime.context, bool(state.get("started")))
    return {"status": view.status, "step": view.step, "message": view.message}


def _run_step(step: str, runtime: Runtime[FlowContext]) -> FlowState:
    """调用既有业务服务；生成草稿后由下一轮判断停在人审节点。"""
    context = runtime.context
    arguments = {
        "session": context.session,
        "workspace_id": context.workspace_id,
        "owner_id": context.owner_id,
    }
    try:
        if step == "group_portrait":
            # 新资料默认增量提取；旧资料规则升级或手动重新提取仍走原有入口。
            group_portrait.generate(**arguments)
        elif step == "pillar_two":
            data = group_portrait.get_calculation_input(**arguments)
            result = pillar_two.calculate(data)
            portrait = group_portrait.get(**arguments)
            analysis.save_pillar_two(
                **arguments,
                data=data,
                result=result,
                portrait_updated_at=portrait.updated_at.isoformat(),
            )
        else:
            analysis.generate(**arguments, kind=step, request=GenerateAnalysisRequest())
        return {
            "status": "running",
            "step": step,
            "message": "本步已保存，正在检查下一步。",
        }
    except Exception as error:
        context.session.rollback()
        return {"status": "failed", "step": step, "message": str(error)}


def _next(state: FlowState) -> str:
    """只在具备完整前置条件时进入生成节点。"""
    if state.get("status") != "running":
        return END
    step = state.get("step", "")
    return step if step in _STEPS and step != "scenario" else END


def _after_step(state: FlowState) -> str:
    """失败时停止，成功时重新读取持久化结果。"""
    return END if state.get("status") == "failed" else "resolve"


def _graph(saver: PostgresSaver):
    """编排现有服务，不在图状态中存放法律和企业事实。"""
    graph = StateGraph(FlowState, context_schema=FlowContext)
    graph.add_node("resolve", _resolve)
    graph.add_edge(START, "resolve")
    graph.add_conditional_edges("resolve", _next)
    for step in _STEPS:
        if step == "scenario":
            continue
        graph.add_node(step, lambda state, runtime, name=step: _run_step(name, runtime))
        graph.add_conditional_edges(step, _after_step)
    return graph.compile(checkpointer=saver)


def get_state(
    *, session: Session, workspace_id: uuid.UUID, owner_id: uuid.UUID
) -> WorkspaceFlowPublic:
    """读取持久化流程位置，同时用数据库现状修正过期状态。"""
    workspace.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    with PostgresSaver.from_conn_string(_connection_url()) as saver:
        saver.setup()
        snapshot = _graph(saver).get_state(
            {"configurable": {"thread_id": _thread_id(owner_id, workspace_id)}}
        )
    state = snapshot.values or {}
    view = _project(
        FlowContext(owner_id, workspace_id, session), bool(state.get("started"))
    )
    if (
        state.get("status") == "failed"
        and view.status in {"idle", "running"}
        and view.step == state.get("step")
    ):
        return view.model_copy(
            update={
                "status": "failed",
                "message": f"这一步未完成：{state.get('message', '请重试')}",
            }
        )
    return view


def continue_flow(
    *, session: Session, workspace_id: uuid.UUID, owner_id: uuid.UUID
) -> WorkspaceFlowPublic:
    """显式启动或续跑流程，直到遇到人工审核、缺失输入或完成。"""
    workspace.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    with psycopg.connect(_connection_url(), autocommit=True) as lock_connection:
        lock_id = _lock_id(owner_id, workspace_id)
        locked = lock_connection.execute(
            "SELECT pg_try_advisory_lock(%s)", (lock_id,)
        ).fetchone()[0]
        if not locked:
            raise FlowBusyError
        try:
            with PostgresSaver.from_conn_string(_connection_url()) as saver:
                saver.setup()
                result = _graph(saver).invoke(
                    {"started": True, "status": "running"},
                    {
                        "configurable": {
                            "thread_id": _thread_id(owner_id, workspace_id)
                        },
                        "recursion_limit": 30,
                    },
                    context=FlowContext(owner_id, workspace_id, session),
                )
            view = _project(FlowContext(owner_id, workspace_id, session), True)
            if result.get("status") == "failed":
                return view.model_copy(
                    update={
                        "status": "failed",
                        "message": f"这一步未完成：{result.get('message', '请重试')}",
                    }
                )
            return view
        finally:
            lock_connection.execute("SELECT pg_advisory_unlock(%s)", (lock_id,))


def cleanup(*, owner_id: uuid.UUID, workspace_id: uuid.UUID) -> None:
    """删除 Workspace 时清理其流程检查点。"""
    with PostgresSaver.from_conn_string(_connection_url()) as saver:
        saver.setup()
        saver.delete_thread(_thread_id(owner_id, workspace_id))
