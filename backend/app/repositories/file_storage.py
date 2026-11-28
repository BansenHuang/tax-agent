import os
import shutil
import tempfile
import uuid
from pathlib import Path

from app.core.config import settings


def make_storage_key(
    *, owner_id: uuid.UUID, workspace_id: uuid.UUID, input_id: uuid.UUID
) -> str:
    return f"workspaces/{owner_id}/{workspace_id}/{input_id}"


def _path(storage_key: str) -> Path:
    parts = storage_key.split("/")
    if len(parts) != 4 or parts[0] != "workspaces":
        raise ValueError("Invalid storage key")
    # UUID 校验可阻止存储路径跳出 data 目录。
    if any(str(uuid.UUID(part)) != part for part in parts[1:]):
        raise ValueError("Invalid storage key")
    return settings.DATA_DIR.joinpath(*parts)


def write(storage_key: str, data: bytes) -> None:
    path = _path(storage_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
            temporary_path = temporary.name
            temporary.write(data)
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            Path(temporary_path).unlink(missing_ok=True)


def read(storage_key: str) -> bytes:
    return _path(storage_key).read_bytes()


def delete(storage_key: str) -> None:
    _path(storage_key).unlink(missing_ok=True)


def delete_workspace(*, owner_id: uuid.UUID, workspace_id: uuid.UUID) -> None:
    # 删除 Workspace 时一并清理其文件目录。
    path = _path(
        make_storage_key(
            owner_id=owner_id, workspace_id=workspace_id, input_id=uuid.UUID(int=0)
        )
    ).parent
    if path.exists():
        shutil.rmtree(path)


def delete_user(*, owner_id: uuid.UUID) -> None:
    # 删除用户时级联清理该用户所有 Workspace 文件。
    path = settings.DATA_DIR / "workspaces" / str(owner_id)
    if path.exists():
        shutil.rmtree(path)
