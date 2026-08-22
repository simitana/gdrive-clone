import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import FileObject, Folder, SyncEventType, SyncResourceKind
from app.services import quota_service, storage, sync_service


async def get_owned_folder(db: AsyncSession, owner_id: uuid.UUID, folder_id: uuid.UUID) -> Folder:
    result = await db.execute(
        select(Folder).where(
            Folder.id == folder_id, Folder.owner_id == owner_id, Folder.trashed.is_(False)
        )
    )
    folder = result.scalar_one_or_none()
    if folder is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="pasta não encontrada")
    return folder


async def create_folder(
    db: AsyncSession, owner_id: uuid.UUID, name: str, parent_id: uuid.UUID | None
) -> Folder:
    path = "/"
    if parent_id is not None:
        parent = await get_owned_folder(db, owner_id, parent_id)
        path = f"{parent.path}{parent.id}/"

    folder = Folder(owner_id=owner_id, name=name, parent_id=parent_id, path=path)
    db.add(folder)
    try:
        await db.flush()
        await sync_service.record_event(
            db, owner_id, SyncResourceKind.FOLDER, folder.id, SyncEventType.CREATED, name, parent_id
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="já existe uma pasta com esse nome neste local",
        )
    await db.refresh(folder)
    return folder


async def list_folder_contents(
    db: AsyncSession, owner_id: uuid.UUID, parent_id: uuid.UUID | None
) -> tuple[list[Folder], list[FileObject]]:
    folders_result = await db.execute(
        select(Folder)
        .where(
            Folder.owner_id == owner_id,
            Folder.parent_id == parent_id,
            Folder.trashed.is_(False),
        )
        .order_by(Folder.name)
    )
    files_result = await db.execute(
        select(FileObject)
        .where(
            FileObject.owner_id == owner_id,
            FileObject.folder_id == parent_id,
            FileObject.trashed.is_(False),
        )
        .order_by(FileObject.name)
    )
    return list(folders_result.scalars().all()), list(files_result.scalars().all())


async def rename_folder(
    db: AsyncSession, owner_id: uuid.UUID, folder_id: uuid.UUID, new_name: str
) -> Folder:
    folder = await get_owned_folder(db, owner_id, folder_id)
    folder.name = new_name
    try:
        await sync_service.record_event(
            db,
            owner_id,
            SyncResourceKind.FOLDER,
            folder.id,
            SyncEventType.RENAMED,
            new_name,
            folder.parent_id,
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="já existe uma pasta com esse nome neste local",
        )
    await db.refresh(folder)
    return folder


async def move_folder(
    db: AsyncSession, owner_id: uuid.UUID, folder_id: uuid.UUID, new_parent_id: uuid.UUID | None
) -> Folder:
    folder = await get_owned_folder(db, owner_id, folder_id)
    new_path = "/"
    if new_parent_id is not None:
        new_parent = await get_owned_folder(db, owner_id, new_parent_id)
        if new_parent.id == folder.id or f"{folder.id}/" in new_parent.path:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="não é possível mover uma pasta para dentro dela mesma",
            )
        new_path = f"{new_parent.path}{new_parent.id}/"

    old_prefix = f"{folder.path}{folder.id}/"
    new_prefix = f"{new_path}{folder.id}/"
    folder.parent_id = new_parent_id
    folder.path = new_path
    await db.execute(
        update(Folder)
        .where(Folder.owner_id == owner_id, Folder.path.startswith(old_prefix))
        .values(path=new_prefix + func.substr(Folder.path, len(old_prefix) + 1))
    )
    await sync_service.record_event(
        db, owner_id, SyncResourceKind.FOLDER, folder.id, SyncEventType.MOVED, folder.name, new_parent_id
    )
    await db.commit()
    await db.refresh(folder)
    return folder


async def trash_folder(db: AsyncSession, owner_id: uuid.UUID, folder_id: uuid.UUID) -> None:
    folder = await get_owned_folder(db, owner_id, folder_id)
    prefix = f"{folder.path}{folder.id}/"
    await db.execute(
        update(Folder)
        .where(Folder.owner_id == owner_id, Folder.path.startswith(prefix))
        .values(trashed=True)
    )
    await db.execute(
        update(FileObject)
        .where(FileObject.owner_id == owner_id, FileObject.folder_id == folder.id)
        .values(trashed=True)
    )
    folder.trashed = True
    await db.commit()


async def _get_owned_folder_any_state(
    db: AsyncSession, owner_id: uuid.UUID, folder_id: uuid.UUID
) -> Folder:
    result = await db.execute(
        select(Folder).where(Folder.id == folder_id, Folder.owner_id == owner_id)
    )
    folder = result.scalar_one_or_none()
    if folder is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="pasta não encontrada")
    return folder


async def delete_folder_permanently(
    db: AsyncSession, owner_id: uuid.UUID, folder_id: uuid.UUID
) -> None:
    folder = await _get_owned_folder_any_state(db, owner_id, folder_id)
    prefix = f"{folder.path}{folder.id}/"

    descendant_ids_result = await db.execute(
        select(Folder.id).where(Folder.owner_id == owner_id, Folder.path.startswith(prefix))
    )
    folder_ids = [folder.id, *[row[0] for row in descendant_ids_result.all()]]

    files_result = await db.execute(
        select(FileObject).where(
            FileObject.owner_id == owner_id, FileObject.folder_id.in_(folder_ids)
        )
    )
    files = list(files_result.scalars().all())

    freed_bytes = 0
    for file in files:
        storage.delete_object(file.storage_key)
        freed_bytes += file.size_bytes

    if freed_bytes:
        await quota_service.adjust_storage_used(db, owner_id, -freed_bytes)

    await sync_service.record_event(
        db,
        owner_id,
        SyncResourceKind.FOLDER,
        folder.id,
        SyncEventType.DELETED,
        folder.name,
        folder.parent_id,
    )
    await db.delete(folder)
    await db.commit()
