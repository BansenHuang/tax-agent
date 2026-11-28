import uuid
from datetime import timedelta
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core import security
from app.core.db import engine
from app.main import app
from app.models import User, Workspace
from app.services import group_portrait, workspace_flow
from app.services import workspace as workspace_service


def test_assistant_api_persists_review_boundary_without_duplicate_generation(
    monkeypatch,
) -> None:
    """实际使用 PostgreSQL 检查 API 鉴权、检查点恢复和草稿复用。"""
    user = User(email=f"flow-{uuid.uuid4()}@example.com", hashed_password="test")
    other = User(email=f"flow-{uuid.uuid4()}@example.com", hashed_password="test")
    with Session(engine) as session:
        session.add_all([user, other])
        session.commit()
        workspace = Workspace(name="助手流程测试", owner_id=user.id)
        session.add(workspace)
        session.commit()
        workspace_id, owner_id, other_id = workspace.id, user.id, other.id

    portrait: SimpleNamespace | None = None
    calls = 0

    def get_portrait(**_kwargs):
        """模拟尚无画像及之后待人工确认的草稿。"""
        if portrait is None:
            raise group_portrait.PortraitNotFoundError
        return portrait

    def generate_portrait(**_kwargs):
        """模拟一次模型生成并保留草稿状态。"""
        nonlocal portrait, calls
        calls += 1
        portrait = SimpleNamespace(status="draft")

    monkeypatch.setattr(
        workspace_flow.workspace_input, "list_inputs", lambda **_kwargs: [object()]
    )
    monkeypatch.setattr(workspace_flow.group_portrait, "get", get_portrait)
    monkeypatch.setattr(workspace_flow.group_portrait, "generate", generate_portrait)
    url = f"/api/v1/workspaces/{workspace_id}/assistant"
    headers = {
        "Authorization": f"Bearer {security.create_access_token(owner_id, timedelta(hours=1))}"
    }
    other_headers = {
        "Authorization": f"Bearer {security.create_access_token(other_id, timedelta(hours=1))}"
    }

    try:
        with TestClient(app) as client:
            initial = client.get(f"{url}/state", headers=headers)
            assert initial.status_code == 200
            assert initial.json()["step"] == "group_portrait"
            assert calls == 0

            first = client.post(f"{url}/continue", headers=headers)
            assert first.status_code == 200
            assert first.json()["status"] == "awaiting_review"
            assert calls == 1

            assert (
                client.get(f"{url}/state", headers=headers).json()["status"]
                == "awaiting_review"
            )
            assert (
                client.post(f"{url}/continue", headers=headers).json()["status"]
                == "awaiting_review"
            )
            assert calls == 1
            assert client.get(f"{url}/state", headers=other_headers).status_code == 403
    finally:
        with Session(engine) as session:
            workspace_service.delete_workspace(
                session=session, workspace_id=workspace_id, owner_id=owner_id
            )
            for user_id in (owner_id, other_id):
                item = session.get(User, user_id)
                if item is not None:
                    session.delete(item)
            session.commit()
