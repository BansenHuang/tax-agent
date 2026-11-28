"""记录关系或交易实例冲突的人工处理结果。"""

import sqlalchemy as sa
from alembic import op

revision = "f3a715c062ca"
down_revision = "f2d9b1e6a044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """为冲突记录补充人工选定的稳定实例 ID。"""
    op.add_column("factconflict", sa.Column("resolved_id", sa.String(length=100)))


def downgrade() -> None:
    """移除冲突处理结果列。"""
    op.drop_column("factconflict", "resolved_id")
