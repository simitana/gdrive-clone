import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Folder, SyncEvent, SyncEventType, SyncResourceKind


async def record_event(
    db: AsyncSession,
    owner_id: uuid.UUID,
    resource_kind: SyncResourceKind,
    resource_id: uuid.UUID,
    event_type: SyncEventType,
    name: str,
    folder_id: uuid.UUID | None,
) -> None:
    db.add(
        SyncEvent(
            owner_id=owner_id,
            resource_kind=resource_kind,
            resource_id=resource_id,
            event_type=event_type,
            name=name,
            folder_id=folder_id,
        )
    )


async def list_changes(
    db: AsyncSession, owner_id: uuid.UUID, cursor: int, limit: int
) -> tuple[list[SyncEvent], int]:
    result = await db.execute(
        select(SyncEvent)
        .where(SyncEvent.owner_id == owner_id, SyncEvent.seq > cursor)
        .order_by(SyncEvent.seq)
        .limit(limit)
    )
    events = list(result.scalars().all())
    next_cursor = events[-1].seq if events else cursor
    return events, next_cursor


async def resolve_folder_path(db: AsyncSession, owner_id: uuid.UUID, path: str) -> Folder | None:
    segments = [segment for segment in path.strip("/").split("/") if segment]
    if not segments:
        return None

    parent_id: uuid.UUID | None = None
    folder: Folder | None = None
    parent_path = "/"

    for segment in segments:
        result = await db.execute(
            select(Folder).where(
                Folder.owner_id == owner_id,
                Folder.parent_id == parent_id,
                Folder.name == segment,
                Folder.trashed.is_(False),
            )
        )
        folder = result.scalar_one_or_none()
        if folder is None:
            folder = Folder(owner_id=owner_id, name=segment, parent_id=parent_id, path=parent_path)
            db.add(folder)
            try:
                await db.flush()
            except IntegrityError:
                await db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="conflito ao criar pasta durante resolução de caminho",
                )
            await record_event(
                db,
                owner_id,
                SyncResourceKind.FOLDER,
                folder.id,
                SyncEventType.CREATED,
                folder.name,
                parent_id,
            )
        parent_id = folder.id
        parent_path = f"{parent_path}{folder.id}/"

    await db.commit()
    await db.refresh(folder)
    return folder
