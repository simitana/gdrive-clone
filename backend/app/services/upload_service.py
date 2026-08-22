import math
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import FileObject, FileStatus, SyncEventType, SyncResourceKind, UploadSession, UploadStatus, User
from app.schemas.upload import PartUrl, UploadCompleteRequest, UploadInitRequest, UploadInitResponse
from app.services import quota_service, storage, sync_service

settings = get_settings()


async def init_upload(
    db: AsyncSession, user: User, payload: UploadInitRequest
) -> UploadInitResponse:
    is_update = payload.file_id is not None

    if is_update:
        result = await db.execute(
            select(FileObject).where(FileObject.id == payload.file_id, FileObject.owner_id == user.id)
        )
        file = result.scalar_one_or_none()
        if file is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="arquivo não encontrado"
            )
        delta = payload.size_bytes - file.size_bytes
        if delta > 0:
            await quota_service.ensure_quota_available(db, user, delta)
        storage_key = file.storage_key
    else:
        await quota_service.ensure_quota_available(db, user, payload.size_bytes)
        file = FileObject(
            owner_id=user.id,
            folder_id=payload.folder_id,
            name=payload.name,
            size_bytes=payload.size_bytes,
            mime_type=payload.mime_type,
            storage_key="",
            status=FileStatus.PENDING,
        )
        db.add(file)
        try:
            await db.flush()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="já existe um arquivo com esse nome neste local",
            )
        storage_key = storage.build_storage_key(user.id, file.id)
        file.storage_key = storage_key

    is_multipart = payload.size_bytes > settings.multipart_threshold_bytes
    chunk_size = settings.chunk_size_bytes
    expires_at = datetime.now(timezone.utc) + timedelta(
        seconds=settings.presigned_url_expire_seconds
    )

    if is_multipart:
        total_parts = max(1, math.ceil(payload.size_bytes / chunk_size))
        minio_upload_id = storage.create_multipart_upload(storage_key, payload.mime_type)
        parts = [
            PartUrl(
                part_number=n,
                url=storage.presigned_part_url(
                    storage_key, minio_upload_id, n, settings.presigned_url_expire_seconds
                ),
            )
            for n in range(1, total_parts + 1)
        ]
        single_url = None
    else:
        total_parts = 1
        minio_upload_id = None
        parts = []
        single_url = storage.presigned_put_url(
            storage_key, payload.mime_type, settings.presigned_url_expire_seconds
        )

    session = UploadSession(
        file_id=file.id,
        owner_id=user.id,
        storage_key=storage_key,
        minio_upload_id=minio_upload_id,
        total_size_bytes=payload.size_bytes,
        chunk_size_bytes=chunk_size,
        total_parts=total_parts,
        is_update=is_update,
        status=UploadStatus.IN_PROGRESS,
        expires_at=expires_at,
    )
    db.add(session)
    file.status = FileStatus.UPLOADING
    await db.commit()

    return UploadInitResponse(
        file_id=file.id,
        upload_session_id=session.id,
        is_multipart=is_multipart,
        chunk_size_bytes=chunk_size,
        total_parts=total_parts,
        parts=parts,
        single_upload_url=single_url,
        expires_in=settings.presigned_url_expire_seconds,
    )


async def _get_owned_session(
    db: AsyncSession, owner_id: uuid.UUID, session_id: uuid.UUID
) -> UploadSession:
    result = await db.execute(
        select(UploadSession).where(
            UploadSession.id == session_id, UploadSession.owner_id == owner_id
        )
    )
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="sessão de upload não encontrada"
        )
    return session


async def more_part_urls(
    db: AsyncSession, user: User, session_id: uuid.UUID, part_numbers: list[int]
) -> list[PartUrl]:
    session = await _get_owned_session(db, user.id, session_id)
    if session.status != UploadStatus.IN_PROGRESS or session.minio_upload_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="sessão de upload inválida"
        )
    return [
        PartUrl(
            part_number=n,
            url=storage.presigned_part_url(
                session.storage_key,
                session.minio_upload_id,
                n,
                settings.presigned_url_expire_seconds,
            ),
        )
        for n in part_numbers
        if 1 <= n <= session.total_parts
    ]


async def complete_upload(
    db: AsyncSession, user: User, session_id: uuid.UUID, payload: UploadCompleteRequest
) -> FileObject:
    session = await _get_owned_session(db, user.id, session_id)
    if session.status != UploadStatus.IN_PROGRESS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="sessão de upload já finalizada"
        )

    file_result = await db.execute(select(FileObject).where(FileObject.id == session.file_id))
    file = file_result.scalar_one()

    if session.minio_upload_id is not None:
        if len(payload.parts) != session.total_parts:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="quantidade de partes divergente da sessão de upload",
            )
        ordered_parts = sorted(payload.parts, key=lambda p: p.part_number)
        storage.complete_multipart_upload(
            session.storage_key,
            session.minio_upload_id,
            [{"PartNumber": p.part_number, "ETag": p.etag} for p in ordered_parts],
        )
        head = storage.head_object(session.storage_key)
        actual_size = head["ContentLength"]
    else:
        head = storage.head_object(session.storage_key)
        actual_size = head["ContentLength"]

    previous_size = file.size_bytes
    file.status = FileStatus.COMPLETED
    file.size_bytes = actual_size
    file.checksum_sha256 = payload.checksum_sha256
    session.status = UploadStatus.COMPLETED

    if session.is_update:
        file.version += 1
        delta = actual_size - previous_size
        event_type = SyncEventType.UPDATED
    else:
        delta = actual_size
        event_type = SyncEventType.CREATED

    await quota_service.adjust_storage_used(db, user.id, delta)
    await sync_service.record_event(
        db, user.id, SyncResourceKind.FILE, file.id, event_type, file.name, file.folder_id
    )
    await db.commit()
    await db.refresh(file)
    return file


async def abort_upload(db: AsyncSession, user: User, session_id: uuid.UUID) -> None:
    session = await _get_owned_session(db, user.id, session_id)
    if session.status == UploadStatus.IN_PROGRESS and session.minio_upload_id is not None:
        storage.abort_multipart_upload(session.storage_key, session.minio_upload_id)

    if not session.is_update:
        file_result = await db.execute(select(FileObject).where(FileObject.id == session.file_id))
        file = file_result.scalar_one_or_none()
        if file is not None:
            await db.delete(file)

    session.status = UploadStatus.ABORTED
    await db.commit()
