import json
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from langgraph.store.memory import InMemoryStore

from app.agents.group_portrait_context import PortraitContext
from app.models import GroupPortrait
from app.schemas.group_portrait import (
    CalculatorDraft,
    GroupPortraitContent,
    PortraitEntity,
    PortraitRelation,
    SourceRef,
)
from app.services import group_portrait as portrait_service
from app.services.group_portrait import (
    _calculator_missing,
    _check_sources,
    _normalize_relation_endpoints,
    _public,
)
from app.tools.group_portrait_files import parse_workspace_input, read_workspace_memory


def test_source_validation_rejects_cross_workspace_input() -> None:
    """验证画像不能引用其他 Workspace 的资料。"""
    own_input = uuid.uuid4()
    foreign_input = uuid.uuid4()
    content = GroupPortraitContent(
        entities=[
            PortraitEntity(
                key="a",
                name="A",
                sources=[SourceRef(input_id=foreign_input, quote="A 公司")],
            )
        ]
    )
    with pytest.raises(ValueError, match="outside this Workspace"):
        _check_sources(content, {own_input})


def test_relation_requires_existing_entity_and_source() -> None:
    """验证关系的两端必须是画像中存在的公司。"""
    input_id = uuid.uuid4()
    source = SourceRef(input_id=input_id, quote="A 公司")
    content = GroupPortraitContent(
        entities=[PortraitEntity(key="a", name="A", sources=[source])],
        ownership=[PortraitRelation(source="a", target="b", sources=[source])],
    )
    with pytest.raises(ValueError, match="unknown entity"):
        _check_sources(content, {input_id})


def test_relation_names_are_mapped_to_existing_entity_keys() -> None:
    """验证模型用公司全名作端点时只进行精确匹配的转换。"""
    input_id = uuid.uuid4()
    source = SourceRef(input_id=input_id, quote="甲持有乙")
    content = GroupPortraitContent(
        entities=[
            PortraitEntity(key="parent", name="甲公司", sources=[source]),
            PortraitEntity(key="child", name="乙公司", sources=[source]),
        ],
        ownership=[
            PortraitRelation(source="甲公司", target="乙公司", sources=[source])
        ],
    )
    _normalize_relation_endpoints(content)
    _check_sources(content, {input_id})
    assert (content.ownership[0].source, content.ownership[0].target) == (
        "parent",
        "child",
    )


def test_unknown_calculator_values_remain_missing() -> None:
    """验证计算器缺失字段会被列出，而非自动补零。"""
    content = GroupPortraitContent(calculator_draft=CalculatorDraft(fiscal_year=2026))
    missing = _calculator_missing(content)
    assert "entities" in missing
    assert "consolidated_revenues[2022]" in missing
    assert "calculator_sources" in missing


def test_new_input_makes_confirmed_portrait_stale(monkeypatch) -> None:
    """验证新增资料会使已确认画像过期。"""
    input_id = uuid.uuid4()
    portrait = GroupPortrait(
        workspace_id=uuid.uuid4(),
        status="confirmed",
        content=GroupPortraitContent().model_dump(mode="json"),
        source_input_ids=[str(input_id)],
    )
    monkeypatch.setattr(
        portrait_service.fact_projection,
        "current_content",
        lambda *_: GroupPortraitContent(),
    )
    result = _public(None, portrait, [str(input_id), str(uuid.uuid4())])
    assert result.status == "stale"
    assert not result.calculator_ready


def test_file_tool_rejects_other_workspace_input_before_reading_database() -> None:
    """验证文件工具在读取数据库前就拒绝越权的资料 ID。"""
    context = PortraitContext(uuid.uuid4(), uuid.uuid4(), frozenset({uuid.uuid4()}))
    runtime = SimpleNamespace(context=context)
    with pytest.raises(ValueError, match="does not belong"):
        parse_workspace_input.func(str(uuid.uuid4()), runtime)


def test_memory_tool_ignores_stale_store_snapshot(monkeypatch) -> None:
    """验证记忆只读当前事实表，不回退到旧 Store 快照。"""
    owner_id, workspace_id, input_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    context = PortraitContext(owner_id, workspace_id, frozenset({input_id}))
    store = InMemoryStore()
    store.put(
        ("group_portrait", str(owner_id), str(uuid.uuid4())),
        "confirmed",
        {"source_input_ids": [str(input_id)], "content": {"entities": ["wrong"]}},
    )
    runtime = SimpleNamespace(context=context, store=store)
    monkeypatch.setattr(
        "app.tools.group_portrait_files.fact_projection.current_content",
        lambda *_: GroupPortraitContent(
            entities=[PortraitEntity(key="right", name="right", sources=[])]
        ),
    )
    assert "wrong" not in read_workspace_memory.func(runtime)
    store.put(
        ("group_portrait", str(owner_id), str(workspace_id)),
        "confirmed",
        {"source_input_ids": [str(input_id)], "content": {"entities": ["right"]}},
    )
    assert "right" in read_workspace_memory.func(runtime)


def test_calculator_input_requires_confirmed_complete_portrait(monkeypatch) -> None:
    """验证未确认或缺字段的画像不能进入计算器。"""
    monkeypatch.setattr(
        portrait_service,
        "get",
        lambda **kwargs: SimpleNamespace(
            calculator_ready=False, calculator_missing=["A 国.domestic_topup_tax"]
        ),
    )
    with pytest.raises(portrait_service.PortraitNotReadyError):
        portrait_service.get_calculation_input(
            session=None, workspace_id=uuid.uuid4(), owner_id=uuid.uuid4()
        )


def test_calculator_input_uses_confirmed_portrait_values(monkeypatch) -> None:
    """验证已确认画像的计算候选字段可转换为计算器输入。"""
    sample_path = (
        Path(__file__).parents[2]
        / "examples/pillar_two/fictional_group_input_2026.json"
    )
    sample = json.loads(sample_path.read_text())
    content = GroupPortraitContent(
        calculator_draft=CalculatorDraft.model_validate(sample)
    )
    monkeypatch.setattr(
        portrait_service,
        "get",
        lambda **kwargs: SimpleNamespace(calculator_ready=True, content=content),
    )
    calculation_in = portrait_service.get_calculation_input(
        session=None, workspace_id=uuid.uuid4(), owner_id=uuid.uuid4()
    )
    assert calculation_in.fiscal_year == 2026
    assert len(calculation_in.entities) == 3
