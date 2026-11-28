"""增加事实版本、来源、冲突及 Workspace 聊天记录。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f1c7a93d5b20"
down_revision = "8e5a2c4b9d11"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """建立可审计的事实及聊天表，旧输入默认继续有效。"""
    op.add_column(
        "workspaceinput",
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "workspaceinput", sa.Column("archived_at", sa.DateTime(timezone=True))
    )
    op.add_column("workspaceinput", sa.Column("extracted_with", sa.String(length=100)))
    op.create_index("ix_workspaceinput_active", "workspaceinput", ["active"])
    op.create_table(
        "workspacefact",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("fact_key", sa.String(length=500), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("value", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("superseded_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], ondelete="CASCADE"),
        sa.UniqueConstraint(
            "workspace_id", "fact_key", "version", name="uq_fact_version"
        ),
    )
    op.create_index("ix_workspacefact_workspace_id", "workspacefact", ["workspace_id"])
    op.create_index("ix_workspacefact_fact_key", "workspacefact", ["fact_key"])
    op.create_index("ix_workspacefact_active", "workspacefact", ["active"])
    op.create_index(
        "uq_workspacefact_current",
        "workspacefact",
        ["workspace_id", "fact_key"],
        unique=True,
        postgresql_where=sa.text("active = true"),
    )
    op.create_table(
        "factprovenance",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("fact_id", sa.Uuid(), nullable=False),
        sa.Column("source_type", sa.String(length=20), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("page", sa.Integer()),
        sa.Column("quote", sa.Text(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["fact_id"], ["workspacefact.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_factprovenance_fact_id", "factprovenance", ["fact_id"])
    op.create_table(
        "factconflict",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("candidate", postgresql.JSONB(), nullable=False),
        sa.Column("possible_fact_keys", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], ondelete="CASCADE"),
    )
    op.create_table(
        "workspacechatmessage",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=10), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], ondelete="CASCADE"),
    )
    op.create_table(
        "workspacechataction",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("preview", postgresql.JSONB(), nullable=False),
        sa.Column("base_version", sa.String()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["message_id"], ["workspacechatmessage.id"], ondelete="CASCADE"
        ),
    )


def downgrade() -> None:
    """撤销事实和聊天表。"""
    op.drop_table("workspacechataction")
    op.drop_table("workspacechatmessage")
    op.drop_table("factconflict")
    op.drop_index("ix_factprovenance_fact_id", table_name="factprovenance")
    op.drop_table("factprovenance")
    op.drop_index("uq_workspacefact_current", table_name="workspacefact")
    op.drop_index("ix_workspacefact_active", table_name="workspacefact")
    op.drop_index("ix_workspacefact_fact_key", table_name="workspacefact")
    op.drop_index("ix_workspacefact_workspace_id", table_name="workspacefact")
    op.drop_table("workspacefact")
    op.drop_index("ix_workspaceinput_active", table_name="workspaceinput")
    op.drop_column("workspaceinput", "extracted_with")
    op.drop_column("workspaceinput", "archived_at")
    op.drop_column("workspaceinput", "active")
