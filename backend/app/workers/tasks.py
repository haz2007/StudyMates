"""Schedule sync jobs. Each job runs its coroutine in a fresh event loop with its own
engine (NullPool): asyncpg connections cannot be shared between event loops."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.services.schedule_sync import due_source_ids, sync_by_id
from app.workers.celery_app import celery_app

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def worker_session() -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            yield session
    finally:
        await engine.dispose()


async def _due() -> list[UUID]:
    async with worker_session() as session:
        return await due_source_ids(session)


async def _sync(source_id: UUID) -> None:
    async with worker_session() as session:
        await sync_by_id(session, source_id)


def _sync_due() -> int:
    """Beat: queue every source that is due (feeds every few hours, the rest daily)."""
    source_ids = asyncio.run(_due())
    for source_id in source_ids:
        sync_source.delay(str(source_id))
    logger.info("schedule_sync_queued", count=len(source_ids))
    return len(source_ids)


def _sync_source(source_id: str) -> None:
    asyncio.run(_sync(UUID(source_id)))


# Registered without decorators: Celery has no type information.
sync_due = celery_app.task(name="schedule.sync_due")(_sync_due)
sync_source = celery_app.task(name="schedule.sync_source", soft_time_limit=120)(_sync_source)
