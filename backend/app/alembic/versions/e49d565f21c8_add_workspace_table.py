"""add workspace table

Revision ID: e49d565f21c8
Revises: fe56fa70289e
Create Date: 2026-11-26 18:20:40.676766

"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

# Alembic 迁移版本标识。
revision = "e49d565f21c8"
down_revision = "fe56fa70289e"
branch_labels = None
depends_on = None


def upgrade():
    # 创建 Workspace 表。
    op.create_table(
        "workspace",
        sa.Column("name", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
        sa.Column(
            "description", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.Column("updated_at", sqlmodel.sql.sqltypes.UTCDateTime(), nullable=True),
        sa.ForeignKeyConstraint(["owner_id"], ["user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    # 表结构与模型定义保持一致。


def downgrade():
    # 回滚时删除 Workspace 表。
    op.drop_table("workspace")
