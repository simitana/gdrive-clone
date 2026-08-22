import uuid
from functools import lru_cache

from arq import create_pool
from arq.connections import RedisSettings
from sqlalchemy import select

from app.config import get_settings
from app.database import AsyncSessionLocal
from app.models import FileObject, FileVersion

settings = get_settings()


@lru_cache
def _redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(settings.redis_url)


async def enqueue_post_upload_processing(file_id: str) -> None:
    pool = await create_pool(_redis_settings())
    await pool.enqueue_job("post_upload_processing", file_id)
    await pool.close()


async def post_upload_processing(ctx, file_id: str) -> None:
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(FileObject).where(FileObject.id == uuid.UUID(file_id)))
        file = result.scalar_one_or_none()
        if file is None:
            return

        version = FileVersion(
            file_id=file.id,
            version=file.version,
            storage_key=file.storage_key,
            size_bytes=file.size_bytes,
            checksum_sha256=file.checksum_sha256,
        )
        db.add(version)
        await db.commit()


class WorkerSettings:
    functions = [post_upload_processing]
    redis_settings = _redis_settings()
