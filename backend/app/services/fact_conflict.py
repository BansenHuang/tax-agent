import uuid

from sqlmodel import Session

from app.models import GroupPortrait, get_datetime_utc
from app.repositories import fact as repository
from app.repositories import group_portrait as portrait_repository
from app.schemas.group_portrait import GroupPortraitContent
from app.services import workspace


def list_conflicts(*, session: Session, workspace_id: uuid.UUID, owner_id: uuid.UUID):
    """按项目权限返回尚待解决的关系和交易身份冲突。"""
    workspace.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    return [
        row
        for row in repository.conflicts(session, workspace_id)
        if row.status == "conflict"
    ]


def resolve(
    *,
    session: Session,
    workspace_id: uuid.UUID,
    owner_id: uuid.UUID,
    conflict_id: uuid.UUID,
    selected_id: str | None,
    create_new: bool,
):
    """人工确认实例身份，再把选定 ID 写回待确认画像草稿。"""
    workspace.get_workspace(
        session=session, workspace_id=workspace_id, owner_id=owner_id
    )
    row = next(
        (
            item
            for item in repository.conflicts(session, workspace_id)
            if item.id == conflict_id
        ),
        None,
    )
    if row is None or row.status != "conflict":
        raise ValueError("Pending conflict not found")
    if create_new == bool(selected_id):
        raise ValueError("Choose an existing instance or explicitly create a new one")
    if selected_id and selected_id not in row.possible_fact_keys:
        raise ValueError("Selected instance is not a conflict candidate")
    portrait: GroupPortrait | None = portrait_repository.get_by_workspace(
        session=session, workspace_id=workspace_id
    )
    if portrait is None or portrait.status != "draft":
        raise ValueError("Current portrait draft is missing")
    content = GroupPortraitContent.model_validate(portrait.content)
    kind = row.candidate["kind"]
    index = row.candidate["index"]
    if kind == "entity":
        items = content.entities
    else:
        items = (
            content.transactions if kind == "transaction" else getattr(content, kind)
        )
    if (
        index >= len(items)
        or items[index].model_dump(mode="json") != row.candidate["value"]
    ):
        raise ValueError("Draft changed since conflict was detected")
    resolved_id = str(uuid.uuid4()) if create_new else selected_id
    assert resolved_id is not None
    if kind == "entity":
        original_key = items[index].key
        items[index].key = resolved_id
        for relation in (
            content.ownership
            + content.business_flows
            + content.money_flows
            + content.transactions
        ):
            relation.source = (
                resolved_id if relation.source == original_key else relation.source
            )
            relation.target = (
                resolved_id if relation.target == original_key else relation.target
            )
    else:
        items[index].id = resolved_id
    portrait.content = content.model_dump(mode="json")
    portrait.updated_at = get_datetime_utc()
    row.status = "resolved"
    row.resolved_id = resolved_id
    row.resolved_at = portrait.updated_at
    session.add_all([portrait, row])
    session.commit()
    session.refresh(row)
    return row
