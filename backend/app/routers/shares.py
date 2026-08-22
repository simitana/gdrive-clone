import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.deps import get_current_user
from app.models import User
from app.schemas.share import ShareCreate, ShareOut
from app.services import share_service

router = APIRouter(prefix="/shares", tags=["shares"])


@router.post("", response_model=ShareOut, status_code=201)
async def create_share(
    payload: ShareCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await share_service.create_share(db, user.id, payload)


@router.get("/resource/{resource_id}", response_model=list[ShareOut])
async def list_shares(
    resource_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await share_service.list_shares_for_resource(db, user.id, resource_id)


@router.delete("/{share_id}", status_code=204)
async def revoke_share(
    share_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await share_service.revoke_share(db, user.id, share_id)
