import uuid

from sqlmodel import Session, col, select

from app.models import WorkspaceChatAction, WorkspaceChatMessage


def list_messages(
    session: Session, workspace_id: uuid.UUID
) -> list[WorkspaceChatMessage]:
    """按时间顺序读取此 Workspace 的聊天记录。"""
    return list(
        session.exec(
            select(WorkspaceChatMessage)
            .where(WorkspaceChatMessage.workspace_id == workspace_id)
            .order_by(col(WorkspaceChatMessage.created_at))
        ).all()
    )


def get_action(session: Session, action_id: uuid.UUID) -> WorkspaceChatAction | None:
    """按主键读取待用户确认的操作。"""
    return session.get(WorkspaceChatAction, action_id)


def pending_actions(
    session: Session, workspace_id: uuid.UUID
) -> list[WorkspaceChatAction]:
    """读取刷新页面后仍待人工确认的候选操作。"""
    return list(
        session.exec(
            select(WorkspaceChatAction)
            .where(
                WorkspaceChatAction.workspace_id == workspace_id,
                WorkspaceChatAction.status == "proposed",
            )
            .order_by(col(WorkspaceChatAction.created_at))
        ).all()
    )
