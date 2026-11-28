import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class PortraitContext:
    owner_id: uuid.UUID
    workspace_id: uuid.UUID
    allowed_input_ids: frozenset[uuid.UUID]
