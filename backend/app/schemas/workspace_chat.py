import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class ChatIntent(BaseModel):
    kind: Literal["answer", "fact_change", "run"]
    answer: str = ""
    fact_key: str | None = None
    value: Any = None
    operation: (
        Literal[
            "workflow",
            "group_portrait",
            "law",
            "pillar_two",
            "case",
            "risk",
            "proposal",
        ]
        | None
    ) = None


class ChatMessagePublic(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    created_at: datetime


class ChatActionPublic(BaseModel):
    id: uuid.UUID
    kind: str
    status: str
    preview: dict
    created_at: datetime


class ChatResponse(BaseModel):
    message: ChatMessagePublic
    action: ChatActionPublic | None = None


class FactHistoryPublic(BaseModel):
    fact_key: str
    current: Any = None
    versions: list[dict]
