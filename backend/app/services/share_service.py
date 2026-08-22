import secrets
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import FileObject, Folder, ResourceType, Share
from app.schemas.share import ShareCreate


async def _assert_owns_resource(
    db: AsyncSession, owner_id: uuid.UUID, resource_type: ResourceType, resource_id: uuid.UUID
) -> None:
    model = FileObject if resource_type == ResourceType.FILE else Folder
    result = await db.execute(
        select(model.id).where(model.id == resource_id, model.owner_id == owner_id)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="recurso não encontrado")


async def create_share(db: AsyncSession, owner_id: uuid.UUID, payload: ShareCreate) -> Share:
    await _assert_owns_resource(db, owner_id, payload.resource_type, payload.resource_id)

    share = Share(
        resource_type=payload.resource_type,
        resource_id=payload.resource_id,
        owner_id=owner_id,
        shared_with_email=payload.shared_with_email,
        role=payload.role,
        expires_at=payload.expires_at,
        token=secrets.token_urlsafe(32) if payload.public else None,
    )
    db.add(share)
    await db.commit()
    await db.refresh(share)
    return share


async def list_shares_for_resource(
    db: AsyncSession, owner_id: uuid.UUID, resource_id: uuid.UUID
) -> list[Share]:
    result = await db.execute(
        select(Share).where(Share.owner_id == owner_id, Share.resource_id == resource_id)
    )
    return list(result.scalars().all())


async def revoke_share(db: AsyncSession, owner_id: uuid.UUID, share_id: uuid.UUID) -> None:
    result = await db.execute(
        select(Share).where(Share.id == share_id, Share.owner_id == owner_id)
    )
    share = result.scalar_one_or_none()
    if share is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="compartilhamento não encontrado")
    await db.delete(share)
    await db.commit()
