import uuid

from pydantic import BaseModel


class UploadInitRequest(BaseModel):
    name: str
    size_bytes: int
    mime_type: str = "application/octet-stream"
    folder_id: uuid.UUID | None = None
    file_id: uuid.UUID | None = None


class PartUrl(BaseModel):
    part_number: int
    url: str


class UploadInitResponse(BaseModel):
    file_id: uuid.UUID
    upload_session_id: uuid.UUID
    is_multipart: bool
    chunk_size_bytes: int
    total_parts: int
    parts: list[PartUrl]
    single_upload_url: str | None
    expires_in: int


class UploadPartResult(BaseModel):
    part_number: int
    etag: str


class UploadCompleteRequest(BaseModel):
    parts: list[UploadPartResult] = []
    checksum_sha256: str | None = None


class UploadMorePartsRequest(BaseModel):
    part_numbers: list[int]


class UploadStatusOut(BaseModel):
    upload_session_id: uuid.UUID
    status: str
    file_id: uuid.UUID
