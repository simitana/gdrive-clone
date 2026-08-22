import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas.file import FileOut
from app.schemas.upload import (
    PartUrl,
    UploadCompleteRequest,
    UploadInitRequest,
    UploadInitResponse,
    UploadMorePartsRequest,
)
from app.services import upload_service
from app.workers.tasks import enqueue_post_upload_processing

router = APIRouter(prefix="/uploads", tags=["uploads"])


@router.post("/init", response_model=UploadInitResponse, status_code=201)
async def init_upload(
    payload: UploadInitRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await upload_service.init_upload(db, user, payload)


@router.post("/{session_id}/parts", response_model=list[PartUrl])
async def more_part_urls(
    session_id: uuid.UUID,
    payload: UploadMorePartsRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await upload_service.more_part_urls(db, user, session_id, payload.part_numbers)


@router.post("/{session_id}/complete", response_model=FileOut)
async def complete_upload(
    session_id: uuid.UUID,
    payload: UploadCompleteRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    file = await upload_service.complete_upload(db, user, session_id, payload)
    await enqueue_post_upload_processing(str(file.id))
    return file


@router.post("/{session_id}/abort", status_code=204)
async def abort_upload(
    session_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await upload_service.abort_upload(db, user, session_id)
