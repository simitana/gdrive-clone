import uuid

from fastapi import HTTPException, status
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User


async def ensure_quota_available(db: AsyncSession, user: User, additional_bytes: int) -> None:
    if user.storage_used_bytes + additional_bytes > user.storage_quota_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="cota de armazenamento excedida",
        )


async def adjust_storage_used(db: AsyncSession, user_id: uuid.UUID, delta_bytes: int) -> None:
    await db.execute(
        update(User)
        .where(User.id == user_id)
        .values(storage_used_bytes=User.storage_used_bytes + delta_bytes)
    )
