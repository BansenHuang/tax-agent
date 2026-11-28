import base64
import io
import uuid

from langchain.tools import ToolRuntime, tool
from openai import OpenAI
from pypdf import PdfReader
from sqlmodel import Session

from app.agents.group_portrait_context import PortraitContext
from app.core.config import settings
from app.core.db import engine
from app.repositories import file_storage
from app.repositories import workspace_input as input_repository
from app.services import fact_projection


@tool
def parse_workspace_input(input_id: str, runtime: ToolRuntime[PortraitContext]) -> str:
    """解析当前 Workspace 的一份文字、TXT 或 PDF 资料，返回带页码的证据摘要。"""
    parsed_id = uuid.UUID(input_id)
    context = runtime.context
    if context is None:
        raise ValueError("Workspace context is missing")
    if parsed_id not in context.allowed_input_ids:
        raise ValueError("Input does not belong to this Workspace")
    with Session(engine) as session:
        item = input_repository.get_by_id(session=session, input_id=parsed_id)
        if item is None or item.workspace_id != context.workspace_id or not item.active:
            raise ValueError("Input does not belong to this Workspace")
        if item.kind == "text":
            return f"input_id={parsed_id}; type=text; content:\n{item.content or ''}"
        if item.storage_key is None:
            raise ValueError("Input file is missing")
        # storage_key 由服务端生成，文件仓库还会再次验证路径格式。
        expected = file_storage.make_storage_key(
            owner_id=context.owner_id,
            workspace_id=context.workspace_id,
            input_id=parsed_id,
        )
        if item.storage_key != expected:
            raise ValueError("Input file path is invalid")
        data = file_storage.read(item.storage_key)
        filename = item.filename or ""
    if filename.lower().endswith(".txt"):
        return f"input_id={parsed_id}; type=text; content:\n{data.decode('utf-8-sig')}"
    if not filename.lower().endswith(".pdf") or not data.startswith(b"%PDF-"):
        raise ValueError("Only PDF and UTF-8 TXT files are supported")
    if len(PdfReader(io.BytesIO(data)).pages) > 256:
        raise ValueError("PDF exceeds 256 pages")
    if not settings.DASHSCOPE_API_KEY:
        raise RuntimeError("DASHSCOPE_API_KEY is not configured")
    client = OpenAI(
        api_key=settings.DASHSCOPE_API_KEY,
        base_url=settings.DASHSCOPE_BASE_URL,
        timeout=300,
    )
    encoded = base64.b64encode(data).decode("ascii")
    response = client.chat.completions.create(
        model="qwen3.8-flash",
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "file",
                        "file": {
                            "file_data": f"data:application/pdf;base64,{encoded}",
                            "filename": filename,
                        },
                    },
                    {
                        "type": "text",
                        "text": "逐页提取公司、股权、税收居民地依据、业务职能、财务、交易和资金流事实。每项写出页码及原文短引文；未知内容不要推断。",
                    },
                ],
            }
        ],
        max_tokens=8192,
        extra_body={"include_tool_usage": True},
    )
    content = response.choices[0].message.content
    if not content:
        raise ValueError("PDF parser returned no content")
    return f"input_id={parsed_id}; filename={filename}; extracted evidence:\n{content}"


@tool
def read_workspace_memory(runtime: ToolRuntime[PortraitContext]) -> str:
    """只从事实表读取本项目当前有效值，不读取历史原文或旧快照。"""
    context = runtime.context
    if context is None:
        return "No confirmed Workspace memory"
    with Session(engine) as session:
        return fact_projection.current_content(
            session, context.workspace_id
        ).model_dump_json()
