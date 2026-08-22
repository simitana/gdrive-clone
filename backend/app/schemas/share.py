import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr

from app.models.share import ResourceType, ShareRole


class ShareCreate(BaseModel):
    resource_type: ResourceType
    resource_id: uuid.UUID
    shared_with_email: EmailStr | None = None
    role: ShareRole = ShareRole.VIEWER
    expires_at: datetime | None = None
    public: bool = False


class ShareOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    resource_type: ResourceType
    resource_id: uuid.UUID
    shared_with_email: str | None
    token: str | None
    role: ShareRole
    expires_at: datetime | None
    created_at: datetime
