import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import FileObject, SyncEventType, SyncResourceKind
from app.services import quota_service, storage, sync_service
from app.config import get_settings

settings = get_settings()


async def get_owned_file(db: AsyncSession, owner_id: uuid.UUID, file_id: uuid.UUID) -> FileObject:
    result = await db.execute(
        select(FileObject).where(FileObject.id == file_id, FileObject.owner_id == owner_id)
    )
    file = result.scalar_one_or_none()
    if file is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="arquivo não encontrado")
    return file


async def rename_file(
    db: AsyncSession, owner_id: uuid.UUID, file_id: uuid.UUID, new_name: str
) -> FileObject:
    file = await get_owned_file(db, owner_id, file_id)
    file.name = new_name
    await sync_service.record_event(
        db, owner_id, SyncResourceKind.FILE, file.id, SyncEventType.RENAMED, new_name, file.folder_id
    )
    await db.commit()
    await db.refresh(file)
    return file


async def move_file(
    db: AsyncSession, owner_id: uuid.UUID, file_id: uuid.UUID, folder_id: uuid.UUID | None
) -> FileObject:
    file = await get_owned_file(db, owner_id, file_id)
    file.folder_id = folder_id
    await sync_service.record_event(
        db, owner_id, SyncResourceKind.FILE, file.id, SyncEventType.MOVED, file.name, folder_id
    )
    await db.commit()
    await db.refresh(file)
    return file


async def trash_file(db: AsyncSession, owner_id: uuid.UUID, file_id: uuid.UUID) -> None:
    file = await get_owned_file(db, owner_id, file_id)
    file.trashed = True
    await db.commit()


async def delete_file_permanently(db: AsyncSession, owner_id: uuid.UUID, file_id: uuid.UUID) -> None:
    file = await get_owned_file(db, owner_id, file_id)
    storage.delete_object(file.storage_key)
    await quota_service.adjust_storage_used(db, owner_id, -file.size_bytes)
    await sync_service.record_event(
        db, owner_id, SyncResourceKind.FILE, file.id, SyncEventType.DELETED, file.name, file.folder_id
    )
    await db.delete(file)
    await db.commit()


def build_download_url(file: FileObject) -> str:
    return storage.presigned_get_url(
        file.storage_key, settings.presigned_url_expire_seconds, filename=file.name
    )
