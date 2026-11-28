import uuid

from sqlmodel import Session, col, func, select

from app.models import Workspace


def count_by_owner(*, session: Session, owner_id: uuid.UUID) -> int:
    statement = (
        select(func.count())
        .select_from(Workspace)
        .where(Workspace.owner_id == owner_id)
    )
    return session.exec(statement).one()


def list_by_owner(
    *, session: Session, owner_id: uuid.UUID, skip: int = 0, limit: int = 100
) -> list[Workspace]:
    statement = (
        select(Workspace)
        .where(Workspace.owner_id == owner_id)
        .order_by(col(Workspace.updated_at).desc())
        .offset(skip)
        .limit(limit)
    )
    return list(session.exec(statement).all())


def get_by_id(*, session: Session, workspace_id: uuid.UUID) -> Workspace | None:
    return session.get(Workspace, workspace_id)


def list_ids_by_owner(*, session: Session, owner_id: uuid.UUID) -> list[uuid.UUID]:
    """查询用户拥有的全部 Workspace ID，供删除用户后的记忆清理使用。"""
    return list(
        session.exec(select(Workspace.id).where(Workspace.owner_id == owner_id)).all()
    )


def add(*, session: Session, workspace: Workspace) -> None:
    session.add(workspace)


def delete(*, session: Session, workspace: Workspace) -> None:
    session.delete(workspace)
