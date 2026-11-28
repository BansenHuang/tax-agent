"""将 Workspace 文件内容迁至本地目录

Revision ID: af7f2d60bfbd
Revises: 463f3fedc3ba
Create Date: 2026-11-27 10:58:32.504775

"""

import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op

from app.core.config import settings

revision = "af7f2d60bfbd"
down_revision = "463f3fedc3ba"
branch_labels = None
depends_on = None


def _file_rows(connection):
    return (
        connection.execute(
            sa.text(
                "SELECT i.id, i.workspace_id, w.owner_id "
                "FROM workspaceinput AS i JOIN workspace AS w ON w.id = i.workspace_id "
                "WHERE i.kind = 'file'"
            )
        )
        .mappings()
        .all()
    )


def upgrade():
    connection = op.get_bind()
    op.add_column(
        "workspaceinput",
        sa.Column(
            "storage_key", sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True
        ),
    )
    # 先导出旧文件，再删除数据库二进制列；导出失败会阻止迁移完成。
    for row in _file_rows(connection):
        data = connection.execute(
            sa.text("SELECT file_data FROM workspaceinput WHERE id = :id"),
            {"id": row["id"]},
        ).scalar_one()
        if data is None:
            raise RuntimeError("Workspace file data is missing")
        key = f"workspaces/{row['owner_id']}/{row['workspace_id']}/{row['id']}"
        path = settings.DATA_DIR / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(bytes(data))
        connection.execute(
            sa.text("UPDATE workspaceinput SET storage_key = :key WHERE id = :id"),
            {"key": key, "id": row["id"]},
        )
    op.drop_column("workspaceinput", "file_data")


def downgrade():
    connection = op.get_bind()
    op.add_column(
        "workspaceinput", sa.Column("file_data", sa.LargeBinary(), nullable=True)
    )
    # 回滚时从本地文件恢复二进制列；文件缺失则停止回滚。
    for row in _file_rows(connection):
        key = connection.execute(
            sa.text("SELECT storage_key FROM workspaceinput WHERE id = :id"),
            {"id": row["id"]},
        ).scalar_one()
        if key is None:
            raise RuntimeError("Workspace storage key is missing")
        data = (settings.DATA_DIR / key).read_bytes()
        connection.execute(
            sa.text("UPDATE workspaceinput SET file_data = :data WHERE id = :id"),
            {"data": data, "id": row["id"]},
        )
    op.drop_column("workspaceinput", "storage_key")
