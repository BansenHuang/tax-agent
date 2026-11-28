import uuid

from sqlmodel import Session, select

from app.models import GroupPortrait


def get_by_workspace(
    *, session: Session, workspace_id: uuid.UUID
) -> GroupPortrait | None:
    """按 Workspace ID 查询一条集团画像数据库记录。"""
    return session.exec(
        select(GroupPortrait).where(GroupPortrait.workspace_id == workspace_id)
    ).first()


def save(*, session: Session, portrait: GroupPortrait) -> GroupPortrait:
    """提交画像记录。

    新对象会插入，已从数据库读取并修改的对象会更新；刷新后返回最新字段值。
    """
    session.add(portrait)
    session.commit()
    session.refresh(portrait)
    return portrait
