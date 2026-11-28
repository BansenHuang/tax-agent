"""为 Workspace 增加集团画像结果"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b7d8c0e11a2f"
down_revision = "af7f2d60bfbd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """创建保存 Workspace 集团画像结果的数据库表与索引。"""
    op.create_table(
        "groupportrait",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("content", postgresql.JSONB(), nullable=False),
        sa.Column("source_input_ids", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("workspace_id"),
    )
    op.create_index("ix_groupportrait_workspace_id", "groupportrait", ["workspace_id"])


def downgrade() -> None:
    """撤销集团画像表和索引。"""
    op.drop_index("ix_groupportrait_workspace_id", table_name="groupportrait")
    op.drop_table("groupportrait")
