"""所有后端测试必须使用独立数据库，避免测试清理删除开发数据。"""

import atexit
import os
import tempfile
from pathlib import Path

from pydantic import PostgresDsn, TypeAdapter
from sqlalchemy.engine import make_url

from app.core.config import settings

source = make_url(str(settings.DATABASE_URL))
test_url = os.environ.get("TEST_DATABASE_URL") or source.set(
    database=f"{source.database}_test"
).render_as_string(hide_password=False)
target = make_url(test_url)
if not target.database or not target.database.endswith("_test"):
    raise RuntimeError("后端测试数据库名称必须以 _test 结尾，禁止使用开发库")
if target.database == source.database:
    raise RuntimeError("后端测试不能连接开发数据库")

settings.DATABASE_URL = TypeAdapter(PostgresDsn).validate_python(test_url)
_test_data = tempfile.TemporaryDirectory(prefix="tax-agent-pytest-")
atexit.register(_test_data.cleanup)
settings.DATA_DIR = Path(_test_data.name)
