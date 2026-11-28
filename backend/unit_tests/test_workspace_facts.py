import uuid

from sqlmodel import Session

from app.core.db import engine
from app.models import User, Workspace, WorkspaceInput
from app.schemas.group_portrait import (
    GroupPortraitContent,
    PortraitEntity,
    PortraitRelation,
    PortraitTransaction,
    SourceRef,
)
from app.services import fact
from app.services.fact_projection import confirm_content


def test_fact_versions_provenance_and_archive() -> None:
    """同一字段多次覆盖后只读取最新值，旧值和来源仍可追溯。"""
    with Session(engine) as session:
        user = User(email=f"fact-{uuid.uuid4()}@example.com", hashed_password="test")
        session.add(user)
        session.flush()
        workspace = Workspace(owner_id=user.id, name="Fact audit")
        session.add(workspace)
        session.flush()
        first = WorkspaceInput(
            workspace_id=workspace.id, kind="text", content="居民地为 HK"
        )
        second = WorkspaceInput(
            workspace_id=workspace.id, kind="text", content="居民地改为 CN"
        )
        corroborating = WorkspaceInput(
            workspace_id=workspace.id, kind="text", content="居民地为 CN"
        )
        session.add_all([first, second, corroborating])
        session.commit()
        key = "entity/company_a/tax_residence"
        try:
            fact.confirm_value(
                session=session,
                workspace_id=workspace.id,
                fact_key=key,
                value="HK",
                source_type_name="text_input",
                source_id=first.id,
                quote="居民地为 HK",
            )
            fact.confirm_value(
                session=session,
                workspace_id=workspace.id,
                fact_key=key,
                value="CN",
                source_type_name="text_input",
                source_id=second.id,
                quote="居民地改为 CN",
            )
            fact.confirm_value(
                session=session,
                workspace_id=workspace.id,
                fact_key=key,
                value="CN",
                source_type_name="text_input",
                source_id=corroborating.id,
                quote="居民地为 CN",
            )
            assert fact.current_values(session, workspace.id)[key] == "CN"
            history = fact.history(session, workspace.id, key)
            assert len(history) == 2
            assert history[0]["version"] == 2
            assert len(history[0]["sources"]) == 2
            assert history[1]["value"] == "HK"
            assert history[1]["status"] == "superseded"

            fact.archive_input(
                session=session,
                workspace_id=workspace.id,
                owner_id=user.id,
                input_id=second.id,
            )
            assert fact.current_values(session, workspace.id)[key] == "CN"
            fact.archive_input(
                session=session,
                workspace_id=workspace.id,
                owner_id=user.id,
                input_id=corroborating.id,
            )
            assert key not in fact.current_values(session, workspace.id)
            assert (
                fact.history(session, workspace.id, key)[0]["status"] == "unsupported"
            )
        finally:
            session.delete(user)
            session.commit()


def test_chat_can_add_missing_field_only_to_known_instance() -> None:
    """聊天可补足已识别实体字段，但不能凭空创建身份或改写交易身份。"""
    values = {
        "entity/company_a/name": "A 公司",
        "transaction/loan_1/source": "company_a",
        "transaction/loan_1/target": "company_b",
    }
    assert fact.can_supplement_key("entity/company_a/tax_residence", values)
    assert fact.can_supplement_key("transaction/loan_1/interest_rate", values)
    assert not fact.can_supplement_key("entity/unknown/tax_residence", values)
    assert not fact.can_supplement_key("transaction/loan_1/period", values)


def test_reextract_matches_existing_relation_and_conflicts_when_ambiguous() -> None:
    """重复提取复用关系 ID，无法唯一匹配时记录冲突而不新增关系。"""
    with Session(engine) as session:
        user = User(
            email=f"relation-{uuid.uuid4()}@example.com", hashed_password="test"
        )
        session.add(user)
        session.flush()
        workspace = Workspace(owner_id=user.id, name="Relation audit")
        session.add(workspace)
        session.flush()
        source = WorkspaceInput(
            workspace_id=workspace.id, kind="text", content="A 控股 B"
        )
        session.add(source)
        session.commit()
        ref = SourceRef(input_id=source.id, quote="A 控股 B")

        def content(descriptions: list[str]) -> GroupPortraitContent:
            """构造同一资料重提取的关系候选。"""
            return GroupPortraitContent(
                entities=[
                    PortraitEntity(key="a", name="A", sources=[ref]),
                    PortraitEntity(key="b", name="B", sources=[ref]),
                ],
                ownership=[
                    PortraitRelation(
                        source="a",
                        target="b",
                        description=description,
                        sources=[ref],
                    )
                    for description in descriptions
                ],
                transactions=[
                    PortraitTransaction(
                        source="a",
                        target="b",
                        type="loan",
                        period="2026",
                        amount="100",
                        description="年度关联贷款",
                        sources=[ref],
                    )
                ],
            )

        try:
            first_draft = content(["普通股", "优先股"])
            first_draft.ownership[0].id = "model_relation_1"
            first_draft.transactions[0].id = "model_transaction_1"
            first = confirm_content(
                session=session,
                workspace_id=workspace.id,
                content=first_draft,
            )
            session.commit()
            relation_id = first.ownership[0].id
            transaction_id = first.transactions[0].id
            assert relation_id != "model_relation_1"
            assert transaction_id != "model_transaction_1"
            second_draft = content(["普通股"])
            second_draft.ownership[0].id = "model_relation_2"
            second_draft.transactions[0].id = "model_transaction_2"
            again = confirm_content(
                session=session, workspace_id=workspace.id, content=second_draft
            )
            session.commit()
            assert again.ownership[0].id == relation_id
            assert again.transactions[0].id == transaction_id
            key = f"relation/ownership/{relation_id}/description"
            assert len(fact.history(session, workspace.id, key)) == 1
            assert (
                len(
                    fact.history(
                        session,
                        workspace.id,
                        f"transaction/{transaction_id}/description",
                    )
                )
                == 1
            )

            assert first.ownership[1].id != relation_id
            try:
                confirm_content(
                    session=session,
                    workspace_id=workspace.id,
                    content=content(["不明确的股类"]),
                )
            except ValueError as error:
                assert "ambiguous" in str(error)
            else:
                raise AssertionError(
                    "Ambiguous relation was created without confirmation"
                )
            reversed_relation = content(["普通股"])
            reversed_relation.ownership[0].source = "b"
            reversed_relation.ownership[0].target = "a"
            try:
                confirm_content(
                    session=session,
                    workspace_id=workspace.id,
                    content=reversed_relation,
                )
            except ValueError as error:
                assert "ambiguous" in str(error)
            else:
                raise AssertionError("Changed relation endpoints bypassed conflict")
            assert (
                len(
                    [
                        key
                        for key in fact.current_values(session, workspace.id)
                        if key.startswith("relation/ownership/")
                        and key.endswith("/description")
                    ]
                )
                == 2
            )
        finally:
            session.delete(user)
            session.commit()
