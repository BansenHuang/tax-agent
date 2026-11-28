import json
import uuid
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.core.db import engine
from app.main import app
from app.models import KnowledgeDocument, User
from app.schemas.group_portrait import (
    CalculatorDraft,
    GroupPortraitContent,
    PortraitEntity,
    PortraitRelation,
    SourceRef,
)
from app.services import analysis, group_portrait, workspace_chat

ROOT = Path(__file__).resolve().parents[2]


class _MemoryContext:
    """仅替代测试中的 LangGraph 持久连接，不替代业务 Service。"""

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    @classmethod
    def from_conn_string(cls, _url):
        return cls()

    def setup(self):
        return None

    def delete_thread(self, _thread_id):
        return None

    def put(self, *_args):
        return None


def test_golden_demo_api_persists_confirmed_chain(monkeypatch) -> None:
    """经 API 完成上传、人工确认、计算、判例、风险、敏感性和方案。"""
    user = User(email=f"demo-{uuid.uuid4()}@example.com", hashed_password="test")
    law_id = uuid.uuid4()
    case_id = uuid.uuid4()
    with Session(engine) as session:
        session.add(user)
        session.add_all(
            [
                KnowledgeDocument(
                    id=law_id,
                    kind="law",
                    title="合成测试法律资料",
                    jurisdiction="中国内地",
                    sha256=uuid.uuid4().hex * 2,
                    pages=["合成测试条款：适用年度与征税权须逐项核验。"],
                ),
                KnowledgeDocument(
                    id=case_id,
                    kind="case",
                    title="合成测试判例资料",
                    jurisdiction="中国内地",
                    sha256=uuid.uuid4().hex * 2,
                    pages=["合成测试判例：实体职能和交易证据应结合审查。"],
                ),
            ]
        )
        session.commit()
        user_id = user.id
    token = security.create_access_token(user_id, timedelta(hours=1))
    headers = {"Authorization": f"Bearer {token}"}
    uploaded_id: uuid.UUID | None = None

    def portrait_content() -> GroupPortraitContent:
        """用固定结构化模型输出模拟真实提取后的候选草稿。"""
        assert uploaded_id is not None
        ref = SourceRef(input_id=uploaded_id, quote="星海控股有限公司")
        names = [
            "星海控股有限公司",
            "星海投资有限公司",
            "星海制造有限公司",
            "星海服务有限公司",
        ]
        countries = ["香港", "香港", "中国内地", "中国内地"]
        calculator = json.loads(
            (ROOT / "examples/end_to_end/pillar_two_input_2026.json").read_text()
        )
        draft = CalculatorDraft.model_validate(
            {**calculator, "sources": [ref.model_dump(mode="json")]}
        )
        return GroupPortraitContent(
            entities=[
                PortraitEntity(
                    key=f"company_{index}",
                    name=name,
                    country=country,
                    tax_residence=country,
                    sources=[ref],
                )
                for index, (name, country) in enumerate(
                    zip(names, countries, strict=True)
                )
            ],
            ownership=[
                PortraitRelation(
                    source="company_0",
                    target="company_1",
                    description="100% 控股",
                    percentage=100,
                    sources=[ref],
                ),
                PortraitRelation(
                    source="company_1",
                    target="company_2",
                    description="100% 控股",
                    percentage=100,
                    sources=[ref],
                ),
            ],
            calculator_draft=draft,
        )

    class _PortraitAgent:
        """返回固定模型输出，保留真实路由、Service、Repository 与人工确认。"""

        def invoke(self, *_args, **_kwargs):
            return {
                "structured_response": portrait_content(),
                "messages": [
                    SimpleNamespace(
                        tool_calls=[
                            {
                                "name": "parse_workspace_input",
                                "args": {"input_id": str(uploaded_id)},
                            }
                        ]
                    )
                ],
            }

    outputs = [
        {
            "summary": "法律适用须核验",
            "findings": [
                {
                    "title": "测试法律规则",
                    "description": "须核验年度和征税权",
                    "sources": [
                        {
                            "source_id": f"knowledge:{law_id}",
                            "page": 1,
                            "quote": "适用年度与征税权须逐项核验",
                        }
                    ],
                }
            ],
        },
        {
            "summary": "判例强调证据",
            "findings": [
                {
                    "title": "测试判例",
                    "description": "结合职能与交易证据",
                    "sources": [
                        {
                            "source_id": f"knowledge:{case_id}",
                            "page": 1,
                            "quote": "实体职能和交易证据应结合审查",
                        }
                    ],
                }
            ],
        },
        {
            "summary": "资料不足时风险待核验",
            "findings": [
                {
                    "title": "职能证据风险",
                    "description": "应补充董事会记录",
                    "risk_level": "unknown",
                    "sources": [
                        {
                            "source_id": f"knowledge:{case_id}",
                            "page": 1,
                            "quote": "实体职能和交易证据应结合审查",
                        }
                    ],
                }
            ],
        },
        {
            "summary": "三种合规方案",
            "options": [
                {
                    "name": name,
                    "actions": ["补充证据"],
                    "tax_effect": "未知",
                    "risk": "待核验",
                    "cost": "未知",
                    "steps": ["核对资料"],
                    "sources": [
                        {
                            "source_id": f"knowledge:{law_id}",
                            "page": 1,
                            "quote": "适用年度与征税权须逐项核验",
                        }
                    ],
                }
                for name in ("A", "B", "C")
            ],
        },
    ]
    # 同一方案先在未试算时生成，后在新增有效试算时重新生成。
    outputs.append(outputs[-1])

    class _FixedModel:
        """按调用顺序提供法律、判例、风险及方案的固定模型结果。"""

        def __init__(self, **_kwargs):
            pass

        def with_structured_output(self, *_args, **_kwargs):
            return self

        def invoke(self, *_args):
            return outputs.pop(0)

    class _FixedChatModel(_FixedModel):
        """提出一个现有字段的纠正，不直接修改数据库。"""

        def invoke(self, *_args):
            return {
                "kind": "fact_change",
                "fact_key": "entity/company_1/tax_residence",
                "value": "中国内地",
            }

    monkeypatch.setattr(group_portrait, "PostgresSaver", _MemoryContext)
    monkeypatch.setattr(group_portrait, "PostgresStore", _MemoryContext)
    monkeypatch.setattr(
        group_portrait, "make_agent", lambda **_kwargs: _PortraitAgent()
    )
    monkeypatch.setattr(analysis, "ChatDeepSeek", _FixedModel)
    monkeypatch.setattr(workspace_chat, "ChatDeepSeek", _FixedChatModel)
    monkeypatch.setattr(settings, "DEEPSEEK_API_KEY", "fixed-output-test")

    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/workspaces/", headers=headers, json={"name": "Golden Demo"}
            )
            assert created.status_code == 201, created.text
            workspace_id = created.json()["id"]
            fixture = (
                ROOT / "examples/end_to_end/china_hong_kong_group_2026.txt"
            ).read_text()
            uploaded = client.post(
                f"/api/v1/workspaces/{workspace_id}/inputs/text",
                headers=headers,
                json={"content": fixture},
            )
            assert uploaded.status_code == 201, uploaded.text
            uploaded_id = uuid.UUID(uploaded.json()["id"])

            base = f"/api/v1/workspaces/{workspace_id}"
            generated = client.post(f"{base}/group-portrait/generate", headers=headers)
            assert generated.status_code == 200, generated.text
            assert generated.json()["status"] == "draft"
            confirmed = client.post(f"{base}/group-portrait/confirm", headers=headers)
            assert confirmed.status_code == 200, confirmed.text
            assert confirmed.json()["status"] == "confirmed"

            def generate_and_confirm(kind: str, document_id: uuid.UUID | None = None):
                """通过真实 API 显式确认一份模型草稿。"""
                response = client.post(
                    f"{base}/analyses/{kind}/generate",
                    headers=headers,
                    json={
                        "knowledge_document_ids": [str(document_id)]
                        if document_id
                        else [],
                        "subject": "2026 年星海集团",
                    },
                )
                assert response.status_code == 200, response.text
                assert response.json()["status"] == "draft"
                confirmation = client.post(
                    f"{base}/analyses/{response.json()['id']}/confirm", headers=headers
                )
                assert confirmation.status_code == 200, confirmation.text
                assert confirmation.json()["status"] == "confirmed"

            generate_and_confirm("law", law_id)
            calculation = client.post(
                f"{base}/pillar-two/calculate-from-portrait", headers=headers
            )
            assert calculation.status_code == 200, calculation.text
            china = next(
                item
                for item in calculation.json()["jurisdictions"]
                if item["name"] == "中国内地"
            )
            assert Decimal(china["topup_tax"]) == Decimal("6.129")
            generate_and_confirm("case", case_id)
            generate_and_confirm("risk")
            generate_and_confirm("proposal")
            results = client.get(f"{base}/analyses", headers=headers).json()
            initial_proposal = next(
                item for item in results if item["kind"] == "proposal"
            )
            assert initial_proposal["status"] == "confirmed"
            assert initial_proposal["dependencies"]["scenario"] == "optional:none"
            pillar_two_result = next(
                item for item in results if item["kind"] == "pillar_two"
            )
            scenario = client.post(
                f"{base}/scenarios",
                headers=headers,
                json={
                    "calculation_id": pillar_two_result["id"],
                    "field": "current_tax_expense",
                    "entity_name": "星海服务有限公司",
                    "value": "10",
                    "reason": "数值敏感性测试",
                },
            )
            assert scenario.status_code == 200, scenario.text
            assert scenario.json()["status"] == "confirmed"
            stale_proposal = client.get(
                f"{base}/analyses/{initial_proposal['id']}", headers=headers
            )
            assert stale_proposal.status_code == 200
            assert stale_proposal.json()["status"] == "stale"
            generate_and_confirm("proposal")

        with TestClient(app) as reloaded:
            persisted = reloaded.get(f"{base}/analyses", headers=headers)
            assert persisted.status_code == 200
            assert {item["kind"] for item in persisted.json()} >= {
                "law",
                "pillar_two",
                "case",
                "risk",
                "scenario",
                "proposal",
            }
            assert (
                reloaded.get(f"{base}/group-portrait", headers=headers).json()["status"]
                == "confirmed"
            )
            assert reloaded.get(f"{base}/inputs/", headers=headers).json()["count"] == 1
            proposal = reloaded.post(
                f"{base}/chat/messages",
                headers=headers,
                json={"content": "星海投资有限公司的税收居民地应为中国内地"},
            )
            assert proposal.status_code == 200, proposal.text
            action = proposal.json()["action"]
            assert action["preview"]["old"] == "香港"
            assert action["preview"]["new"] == "中国内地"
            assert (
                next(
                    item
                    for item in reloaded.get(f"{base}/analyses", headers=headers).json()
                    if item["kind"] == "law"
                )["status"]
                == "confirmed"
            )
            confirmed_change = reloaded.post(
                f"{base}/chat/actions/{action['id']}/confirm", headers=headers
            )
            assert confirmed_change.status_code == 200, confirmed_change.text
            assert (
                next(
                    item
                    for item in reloaded.get(f"{base}/analyses", headers=headers).json()
                    if item["kind"] == "law"
                )["status"]
                == "stale"
            )
            history = reloaded.get(
                f"{base}/facts/entity/company_1/tax_residence/history", headers=headers
            )
            assert history.status_code == 200, history.text
            assert history.json()["current"] == "中国内地"
            assert [row["value"] for row in history.json()["versions"]] == [
                "中国内地",
                "香港",
            ]
    finally:
        with Session(engine) as session:
            persisted_user = session.get(User, user_id)
            if persisted_user:
                session.delete(persisted_user)
            for document_id in (law_id, case_id):
                document = session.get(KnowledgeDocument, document_id)
                if document:
                    session.delete(document)
            session.commit()
