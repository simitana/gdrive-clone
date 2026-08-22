import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas.file import FileOut
from app.schemas.folder import FolderCreate, FolderMove, FolderOut, FolderRename
from app.services import folder_service

router = APIRouter(prefix="/folders", tags=["folders"])


@router.post("", response_model=FolderOut, status_code=201)
async def create_folder(
    payload: FolderCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await folder_service.create_folder(db, user.id, payload.name, payload.parent_id)


@router.get("/root/contents")
async def list_root_contents(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    folders, files = await folder_service.list_folder_contents(db, user.id, None)
    return {
        "folders": [FolderOut.model_validate(f) for f in folders],
        "files": [FileOut.model_validate(f) for f in files],
    }


@router.get("/{folder_id}/contents")
async def list_contents(
    folder_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    folders, files = await folder_service.list_folder_contents(db, user.id, folder_id)
    return {
        "folders": [FolderOut.model_validate(f) for f in folders],
        "files": [FileOut.model_validate(f) for f in files],
    }


@router.patch("/{folder_id}", response_model=FolderOut)
async def rename_folder(
    folder_id: uuid.UUID,
    payload: FolderRename,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await folder_service.rename_folder(db, user.id, folder_id, payload.name)


@router.patch("/{folder_id}/move", response_model=FolderOut)
async def move_folder(
    folder_id: uuid.UUID,
    payload: FolderMove,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await folder_service.move_folder(db, user.id, folder_id, payload.parent_id)


@router.delete("/{folder_id}", status_code=204)
async def trash_folder(
    folder_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await folder_service.trash_folder(db, user.id, folder_id)


@router.delete("/{folder_id}/permanent", status_code=204)
async def delete_folder_permanently(
    folder_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await folder_service.delete_folder_permanently(db, user.id, folder_id)
