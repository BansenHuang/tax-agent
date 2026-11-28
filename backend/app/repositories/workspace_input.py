import uuid

from sqlmodel import Session, col, select

from app.models import WorkspaceInput


def list_by_workspace(
    *, session: Session, workspace_id: uuid.UUID, include_archived: bool = False
) -> list[WorkspaceInput]:
    """列出当前输入；审计时可显式包含归档来源。"""
    statement = (
        select(WorkspaceInput)
        .where(WorkspaceInput.workspace_id == workspace_id)
        .order_by(col(WorkspaceInput.created_at).desc())
    )
    if not include_archived:
        statement = statement.where(WorkspaceInput.active == True)  # noqa: E712
    return list(session.exec(statement).all())


def get_by_id(*, session: Session, input_id: uuid.UUID) -> WorkspaceInput | None:
    return session.get(WorkspaceInput, input_id)


def add(*, session: Session, workspace_input: WorkspaceInput) -> None:
    session.add(workspace_input)
