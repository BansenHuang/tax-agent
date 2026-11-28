import uuid

from sqlmodel import Session, col, select

from app.models import FactConflict, FactProvenance, WorkspaceFact


def current(session: Session, workspace_id: uuid.UUID) -> list[WorkspaceFact]:
    """读取一个 Workspace 中全部当前有效的事实值。"""
    return list(
        session.exec(
            select(WorkspaceFact).where(
                WorkspaceFact.workspace_id == workspace_id,
                WorkspaceFact.active == True,  # noqa: E712
                WorkspaceFact.status == "confirmed",
            )
        ).all()
    )


def versions(
    session: Session, workspace_id: uuid.UUID, fact_key: str
) -> list[WorkspaceFact]:
    """按版本倒序读取一个稳定字段的历史。"""
    return list(
        session.exec(
            select(WorkspaceFact)
            .where(
                WorkspaceFact.workspace_id == workspace_id,
                WorkspaceFact.fact_key == fact_key,
            )
            .order_by(col(WorkspaceFact.version).desc())
        ).all()
    )


def provenance(session: Session, fact_id: uuid.UUID) -> list[FactProvenance]:
    """读取事实版本的全部有效及历史来源。"""
    return list(
        session.exec(
            select(FactProvenance).where(FactProvenance.fact_id == fact_id)
        ).all()
    )


def from_source(session: Session, source_id: uuid.UUID) -> list[FactProvenance]:
    """查找某份输入所支持的所有事实版本。"""
    return list(
        session.exec(
            select(FactProvenance).where(FactProvenance.source_id == source_id)
        ).all()
    )


def conflicts(session: Session, workspace_id: uuid.UUID) -> list[FactConflict]:
    """读取当前 Workspace 的实例身份冲突。"""
    return list(
        session.exec(
            select(FactConflict).where(FactConflict.workspace_id == workspace_id)
        ).all()
    )
