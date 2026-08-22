import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas.file import DownloadUrlOut, FileMove, FileOut, FileRename
from app.services import file_service

router = APIRouter(prefix="/files", tags=["files"])
settings = get_settings()


@router.get("/{file_id}", response_model=FileOut)
async def get_file(
    file_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await file_service.get_owned_file(db, user.id, file_id)


@router.get("/{file_id}/download", response_model=DownloadUrlOut)
async def download_file(
    file_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    file = await file_service.get_owned_file(db, user.id, file_id)
    return DownloadUrlOut(
        url=file_service.build_download_url(file),
        expires_in=settings.presigned_url_expire_seconds,
    )


@router.patch("/{file_id}", response_model=FileOut)
async def rename_file(
    file_id: uuid.UUID,
    payload: FileRename,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await file_service.rename_file(db, user.id, file_id, payload.name)


@router.patch("/{file_id}/move", response_model=FileOut)
async def move_file(
    file_id: uuid.UUID,
    payload: FileMove,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await file_service.move_file(db, user.id, file_id, payload.folder_id)


@router.delete("/{file_id}", status_code=204)
async def trash_file(
    file_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await file_service.trash_file(db, user.id, file_id)


@router.delete("/{file_id}/permanent", status_code=204)
async def delete_file_permanently(
    file_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await file_service.delete_file_permanently(db, user.id, file_id)
