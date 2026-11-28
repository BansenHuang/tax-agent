import uuid
from datetime import datetime

from pydantic import BaseModel


class FactConflictPublic(BaseModel):
    id: uuid.UUID
    candidate: dict
    possible_fact_keys: list[str]
    status: str
    resolved_id: str | None
    created_at: datetime


class ResolveFactConflict(BaseModel):
    selected_id: str | None = None
    create_new: bool = False
