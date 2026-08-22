import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.sync_event import SyncEventType, SyncResourceKind


class SyncEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    seq: int
    resource_kind: SyncResourceKind
    resource_id: uuid.UUID
    event_type: SyncEventType
    name: str
    folder_id: uuid.UUID | None
    created_at: datetime


class SyncChangesOut(BaseModel):
    events: list[SyncEventOut]
    next_cursor: int


class ResolveFolderRequest(BaseModel):
    path: str
