"""The beat job finds due sources and the worker job syncs them, each in its own loop."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, time, timedelta
from uuid import UUID

import pytest
from sqlalchemy import func, select, text

from app.domain.schedule import WeekParity
from app.models import Base, BusyBlock, ScheduleSource, SourceKind, TemplateEntry, User
from app.workers import tasks
from app.workers.celery_app import celery_app


@pytest.fixture
def eager(migrated_database: None) -> Iterator[None]:
    """Run queued jobs in place, on an empty database."""

    async def truncate() -> None:
        tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
        async with tasks.worker_session() as session:
            await session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
            await session.commit()

    asyncio.run(truncate())
    celery_app.conf.task_always_eager = True
    yield
    celery_app.conf.task_always_eager = False


async def _template_source() -> UUID:
    today = datetime.now(UTC).date()
    async with tasks.worker_session() as session:
        user = User(email="worker@example.com", password_hash="x", full_name="Worker")
        source = ScheduleSource(
            kind=SourceKind.TEMPLATE,
            name="Пары",
            timezone="Europe/Moscow",
            term_start=today,
            term_end=today + timedelta(weeks=4),
            parity_anchor=today,
            entries=[
                TemplateEntry(
                    weekday=weekday,
                    starts_at=time(9),
                    ends_at=time(10, 30),
                    weeks=WeekParity.EVERY,
                    title="Лекция",
                )
                for weekday in range(7)
            ],
            breaks=[],
        )
        session.add(user)
        await session.flush()
        source.user_id = user.id
        session.add(source)
        await session.commit()
        return source.id


async def _state(source_id: UUID) -> tuple[int, datetime | None]:
    async with tasks.worker_session() as session:
        blocks = await session.scalar(
            select(func.count()).select_from(BusyBlock).where(BusyBlock.source_id == source_id)
        )
        attempted = await session.scalar(
            select(ScheduleSource.last_attempt_at).where(ScheduleSource.id == source_id)
        )
        return blocks or 0, attempted


def test_beat_runs_the_sync_check_regularly() -> None:
    schedule = celery_app.conf.beat_schedule["sync-due-schedules"]

    assert schedule["task"] == "schedule.sync_due"
    assert schedule["schedule"] <= 30 * 60
    assert {"schedule.sync_due", "schedule.sync_source"} <= set(celery_app.tasks)


def test_due_sources_are_synced(eager: None) -> None:
    source_id = asyncio.run(_template_source())

    queued = tasks.sync_due.delay().get()

    blocks, attempted = asyncio.run(_state(source_id))
    assert queued == 1
    assert blocks >= 20  # every day for about four weeks
    assert attempted is not None
    # Synced a moment ago: nothing is due now.
    assert tasks.sync_due.delay().get() == 0


def test_a_deleted_source_is_skipped(eager: None) -> None:
    tasks.sync_source.delay("00000000-0000-0000-0000-000000000000").get()
