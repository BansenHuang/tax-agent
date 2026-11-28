"""保存 Workspace 后续业务分析结果"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "8e5a2c4b9d11"
down_revision = "b7d8c0e11a2f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """创建各业务模块共享的分析结果表。"""
    op.create_table(
        "workspaceanalysis",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("content", postgresql.JSONB(), nullable=False),
        sa.Column("source_input_ids", postgresql.JSONB(), nullable=False),
        sa.Column("dependencies", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_workspaceanalysis_workspace_id", "workspaceanalysis", ["workspace_id"])
    op.create_table(
        "knowledgedocument",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("jurisdiction", sa.String(length=100), nullable=False),
        sa.Column("source_url", sa.String(length=2000), nullable=True),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("pages", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_knowledgedocument_kind", "knowledgedocument", ["kind"])
    op.create_index("ix_knowledgedocument_jurisdiction", "knowledgedocument", ["jurisdiction"])
    op.create_index("ix_knowledgedocument_sha256", "knowledgedocument", ["sha256"], unique=True)


def downgrade() -> None:
    """撤销业务分析结果表。"""
    op.drop_index("ix_knowledgedocument_sha256", table_name="knowledgedocument")
    op.drop_index("ix_knowledgedocument_jurisdiction", table_name="knowledgedocument")
    op.drop_index("ix_knowledgedocument_kind", table_name="knowledgedocument")
    op.drop_table("knowledgedocument")
    op.drop_index("ix_workspaceanalysis_workspace_id", table_name="workspaceanalysis")
    op.drop_table("workspaceanalysis")
