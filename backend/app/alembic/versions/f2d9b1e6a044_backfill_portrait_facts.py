"""将已有确认画像迁移到当前事实视图。"""

from alembic import op
from sqlmodel import Session, select

from app.models import GroupPortrait, WorkspaceFact
from app.schemas.group_portrait import GroupPortraitContent
from app.services.fact_projection import confirm_content

revision = "f2d9b1e6a044"
down_revision = "f1c7a93d5b20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """保留升级前已确认画像及其来源，避免新事实视图把它误判为空。"""
    with Session(bind=op.get_bind()) as session:
        portraits = session.exec(
            select(GroupPortrait).where(GroupPortrait.status == "confirmed")
        ).all()
        for portrait in portraits:
            existing = session.exec(
                select(WorkspaceFact).where(
                    WorkspaceFact.workspace_id == portrait.workspace_id
                )
            ).first()
            if existing:
                continue
            content = confirm_content(
                session=session,
                workspace_id=portrait.workspace_id,
                content=GroupPortraitContent.model_validate(portrait.content),
            )
            portrait.content = content.model_dump(mode="json")
            session.add(portrait)
        session.flush()


def downgrade() -> None:
    """保留已经确认的事实与来源，不自动删除审计记录。"""
