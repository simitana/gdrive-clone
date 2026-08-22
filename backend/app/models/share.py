import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class ResourceType(str, enum.Enum):
    FILE = "file"
    FOLDER = "folder"


class ShareRole(str, enum.Enum):
    VIEWER = "viewer"
    EDITOR = "editor"


class Share(Base, UUIDPKMixin, TimestampMixin):
    __tablename__ = "shares"

    resource_type: Mapped[ResourceType] = mapped_column(
        Enum(ResourceType, name="resource_type"), nullable=False
    )
    resource_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    shared_with_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    role: Mapped[ShareRole] = mapped_column(
        Enum(ShareRole, name="share_role"), default=ShareRole.VIEWER
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
