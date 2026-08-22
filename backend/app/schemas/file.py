import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.file import FileStatus


class FileRename(BaseModel):
    name: str


class FileMove(BaseModel):
    folder_id: uuid.UUID | None = None


class FileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    folder_id: uuid.UUID | None
    size_bytes: int
    mime_type: str
    version: int
    status: FileStatus
    checksum_sha256: str | None
    created_at: datetime
    updated_at: datetime


class DownloadUrlOut(BaseModel):
    url: str
    expires_in: int
