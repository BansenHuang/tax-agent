import uuid
from typing import Literal

from pydantic import BaseModel, Field


class WorkspaceFlowPublic(BaseModel):
    """向前端说明当前流程停在哪一步，以及下一步由谁执行。"""

    status: Literal[
        "idle", "running", "awaiting_review", "awaiting_input", "completed", "failed"
    ]
    step: Literal[
        "input",
        "group_portrait",
        "law",
        "pillar_two",
        "case",
        "risk",
        "scenario",
        "proposal",
        "done",
    ]
    message: str
    target: str
    review_id: uuid.UUID | None = None
    missing: list[str] = Field(default_factory=list)
