import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock

from langgraph.checkpoint.memory import MemorySaver

from app.services import workspace_flow


def _context() -> workspace_flow.FlowContext:
    """为纯编排测试创建无需真实数据库的上下文。"""
    return workspace_flow.FlowContext(uuid.uuid4(), uuid.uuid4(), Mock())


def test_flow_stops_at_review_and_reuses_confirmed_results(monkeypatch) -> None:
    """一次点击只运行到人审节点；确认后不会重复生成已确认步骤。"""
    context = _context()
    portrait = SimpleNamespace(
        status="draft",
        calculator_ready=True,
        calculator_missing=[],
        updated_at=datetime.now(UTC),
    )
    results: list[SimpleNamespace] = []
    calls: list[str] = []

    monkeypatch.setattr(
        workspace_flow.workspace_input, "list_inputs", lambda **_kwargs: [object()]
    )
    monkeypatch.setattr(
        workspace_flow.group_portrait, "get", lambda **_kwargs: portrait
    )
    monkeypatch.setattr(
        workspace_flow.analysis, "list_results", lambda **_kwargs: results
    )

    def generate_portrait(**_kwargs):
        """模拟画像生成后进入人工审核。"""
        calls.append("group_portrait")
        portrait.status = "draft"

    def generate_analysis(*, kind, **_kwargs):
        """只记录指定步骤并产生对应草稿。"""
        calls.append(kind)
        results.insert(0, SimpleNamespace(kind=kind, status="draft", id=uuid.uuid4()))

    monkeypatch.setattr(workspace_flow.group_portrait, "generate", generate_portrait)
    monkeypatch.setattr(workspace_flow.analysis, "generate", generate_analysis)
    graph = workspace_flow._graph(MemorySaver())
    config = {"configurable": {"thread_id": "test-flow"}}

    first = graph.invoke({"started": True}, config, context=context)
    assert first["status"] == "awaiting_review"
    assert first["step"] == "group_portrait"
    assert calls == []

    portrait.status = "confirmed"
    second = graph.invoke({"started": True}, config, context=context)
    assert second["status"] == "awaiting_review"
    assert second["step"] == "law"
    assert calls == ["law"]

    results[0].status = "confirmed"
    monkeypatch.setattr(
        workspace_flow.group_portrait,
        "get_calculation_input",
        lambda **_kwargs: object(),
    )
    monkeypatch.setattr(workspace_flow.pillar_two, "calculate", lambda _data: object())

    def save_calculation(**_kwargs):
        """记录确定性计算并供后续步骤复用。"""
        calls.append("pillar_two")
        results.insert(
            0, SimpleNamespace(kind="pillar_two", status="confirmed", id=uuid.uuid4())
        )

    monkeypatch.setattr(workspace_flow.analysis, "save_pillar_two", save_calculation)
    third = graph.invoke({"started": True}, config, context=context)
    assert third["status"] == "awaiting_review"
    assert third["step"] == "case"
    assert calls == ["law", "pillar_two", "case"]


def test_flow_skips_optional_sensitivity_input(monkeypatch) -> None:
    """风险确认后无需敏感性假设即可进入方案。"""
    context = _context()
    portrait = SimpleNamespace(
        status="confirmed", calculator_ready=True, calculator_missing=[]
    )
    results = [
        SimpleNamespace(kind=kind, status="confirmed", id=uuid.uuid4())
        for kind in ("risk", "case", "pillar_two", "law")
    ]
    monkeypatch.setattr(
        workspace_flow.workspace_input, "list_inputs", lambda **_kwargs: [object()]
    )
    monkeypatch.setattr(
        workspace_flow.group_portrait, "get", lambda **_kwargs: portrait
    )
    monkeypatch.setattr(
        workspace_flow.analysis, "list_results", lambda **_kwargs: results
    )
    view = workspace_flow._project(context, True)
    assert view.status == "running"
    assert view.step == "proposal"
