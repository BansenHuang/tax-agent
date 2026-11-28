"""添加 Workspace 输入资料表

Revision ID: 463f3fedc3ba
Revises: e49d565f21c8
Create Date: 2026-11-27 10:30:18.750193

"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

# Alembic 迁移版本标识。
revision = "463f3fedc3ba"
down_revision = "e49d565f21c8"
branch_labels = None
depends_on = None


def upgrade():
    # 创建 Workspace 输入资料表。
    op.create_table(
        "workspaceinput",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sqlmodel.sql.sqltypes.AutoString(length=10), nullable=False),
        sa.Column("content", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column(
            "filename", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True
        ),
        sa.Column(
            "content_type", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True
        ),
        sa.Column("file_data", sa.LargeBinary(), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_workspaceinput_workspace_id"),
        "workspaceinput",
        ["workspace_id"],
        unique=False,
    )


def downgrade():
    # 回滚时删除输入资料表。
    op.drop_index(op.f("ix_workspaceinput_workspace_id"), table_name="workspaceinput")
    op.drop_table("workspaceinput")
