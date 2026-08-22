from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas.folder import FolderOut
from app.schemas.sync import ResolveFolderRequest, SyncChangesOut
from app.services import sync_service

router = APIRouter(prefix="/sync", tags=["sync"])


@router.get("/changes", response_model=SyncChangesOut)
async def get_changes(
    cursor: int = Query(default=0, ge=0),
    limit: int = Query(default=500, ge=1, le=2000),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    events, next_cursor = await sync_service.list_changes(db, user.id, cursor, limit)
    return SyncChangesOut(events=events, next_cursor=next_cursor)


@router.post("/resolve-folder", response_model=FolderOut | None)
async def resolve_folder(
    payload: ResolveFolderRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await sync_service.resolve_folder_path(db, user.id, payload.path)
