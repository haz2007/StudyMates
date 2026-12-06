"""Turning a schedule source into busy blocks, and telling what changed.

A sync expands the source over a rolling window (from yesterday to the horizon) and
compares the result with the stored blocks by occurrence key: new keys are added, known
keys with other times or titles are updated, keys that disappeared are removed. Blocks
that ended before the window are history and stay as they were.

The API syncs a source right after it changes; the Celery beat re-syncs feeds by link
every few hours and every other source once a day, so the window keeps moving.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import Select, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.domain.ics import IcsError, expand_ics, parse_calendar
from app.domain.schedule import (
    BusyInterval,
    DateRange,
    WeeklyTemplate,
    expand_template,
)
from app.domain.schedule import TemplateEntry as EntryRule
from app.integrations import ics_fetch
from app.integrations.ics_fetch import IcsFetchError
from app.models import BusyBlock, ScheduleSource, SourceKind
from app.models.base import utcnow

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class SyncChanges:
    added: int = 0
    updated: int = 0
    removed: int = 0
    skipped: int = 0
    truncated: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "added": self.added,
            "updated": self.updated,
            "removed": self.removed,
            "skipped": self.skipped,
            "truncated": self.truncated,
        }


class SyncFailed(Exception):
    def __init__(self, code: str, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def sync_window(now: datetime) -> tuple[datetime, datetime]:
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
    return start, start + timedelta(days=get_settings().schedule_horizon_days)


def with_template() -> tuple[Any, ...]:
    """Loader options: a source together with its template entries and breaks."""
    return selectinload(ScheduleSource.entries), selectinload(ScheduleSource.breaks)


def load_source_query(source_id: UUID) -> Select[ScheduleSource]:
    return (
        select(ScheduleSource)
        .where(ScheduleSource.id == source_id)
        .options(*with_template())
        .execution_options(populate_existing=True)
    )


def _template_intervals(
    source: ScheduleSource, start: datetime, end: datetime
) -> list[BusyInterval]:
    assert source.term_start and source.term_end and source.parity_anchor
    template = WeeklyTemplate(
        timezone=source.timezone,
        term=DateRange(source.term_start, source.term_end),
        parity_anchor=source.parity_anchor,
        entries=tuple(
            EntryRule(
                key=str(entry.id),
                weekday=entry.weekday,
                start=entry.starts_at,
                end=entry.ends_at,
                weeks=entry.weeks,
                title=entry.title,
                place_id=entry.place_id or source.default_place_id,
                online=entry.online,
            )
            for entry in source.entries
        ),
        breaks=tuple(DateRange(pause.start_date, pause.end_date) for pause in source.breaks),
    )
    return expand_template(template, start, end)


def decode_feed(content: bytes) -> str:
    # Postgres text cannot hold NUL; everything else survives the round trip.
    return content.decode("utf-8", errors="replace").replace("\x00", "")


async def refresh_feed(source: ScheduleSource) -> None:
    """Download a feed by link into `source.ics_content`, unless it has not changed."""
    assert source.ics_url is not None
    try:
        feed = await ics_fetch.fetch_ics(
            source.ics_url, etag=source.etag, last_modified=source.last_modified
        )
    except IcsFetchError as error:
        raise SyncFailed(error.code, error.message, status=error.status) from error
    if feed.content is None:
        return
    content = decode_feed(feed.content)
    check_ics(content)
    source.ics_content = content
    source.etag = feed.etag[:200] if feed.etag else None
    source.last_modified = feed.last_modified[:100] if feed.last_modified else None


def check_ics(content: str) -> None:
    try:
        parse_calendar(content)
    except IcsError as error:
        raise SyncFailed("not_ics", "This is not an iCalendar file") from error


def _ics_intervals(
    source: ScheduleSource, start: datetime, end: datetime
) -> tuple[list[BusyInterval], int, bool]:
    if source.ics_content is None:
        raise SyncFailed("not_ics", "The calendar has not been downloaded yet")
    try:
        expansion = expand_ics(parse_calendar(source.ics_content), start, end, source.timezone)
    except IcsError as error:
        raise SyncFailed("not_ics", "This is not an iCalendar file") from error
    intervals = [replace(item, place_id=source.default_place_id) for item in expansion.intervals]
    return intervals, expansion.skipped, expansion.truncated


def _differs(block: BusyBlock, interval: BusyInterval) -> bool:
    return (
        block.starts_at != interval.starts_at
        or block.ends_at != interval.ends_at
        or block.title != interval.title
        or block.location != interval.location
        or block.place_id != interval.place_id
        or block.online != interval.online
    )


async def _apply(
    session: AsyncSession,
    source: ScheduleSource,
    intervals: Sequence[BusyInterval],
    start: datetime,
    end: datetime,
) -> tuple[int, int, int]:
    keys = [interval.key for interval in intervals]
    in_window = and_(BusyBlock.ends_at > start, BusyBlock.starts_at < end)
    # Also blocks with the same key outside the window: an event moved from last month.
    existing = await session.scalars(
        select(BusyBlock).where(
            BusyBlock.source_id == source.id,
            or_(in_window, BusyBlock.occurrence_key.in_(keys)) if keys else in_window,
        )
    )
    by_key = {block.occurrence_key: block for block in existing}

    added = updated = 0
    for interval in intervals:
        block = by_key.pop(interval.key, None)
        if block is None:
            session.add(
                BusyBlock(
                    source_id=source.id,
                    occurrence_key=interval.key,
                    starts_at=interval.starts_at,
                    ends_at=interval.ends_at,
                    title=interval.title,
                    location=interval.location,
                    place_id=interval.place_id,
                    online=interval.online,
                )
            )
            added += 1
        elif _differs(block, interval):
            block.starts_at = interval.starts_at
            block.ends_at = interval.ends_at
            block.title = interval.title
            block.location = interval.location
            block.place_id = interval.place_id
            block.online = interval.online
            updated += 1
    for block in by_key.values():
        await session.delete(block)
    return added, updated, len(by_key)


async def lock_source(session: AsyncSession, source_id: UUID) -> ScheduleSource | None:
    """Re-read the source under a row lock: two syncs of one source run one after another."""
    source: ScheduleSource | None = await session.scalar(
        load_source_query(source_id).with_for_update(of=ScheduleSource)
    )
    return source


async def sync_source(
    session: AsyncSession, source: ScheduleSource, *, download: bool = True
) -> SyncChanges:
    """Rewrite the source's busy blocks. Expects the source to be locked (`lock_source`).

    `download=False` re-expands the stored feed without going to the network, e.g. after
    the source's time zone changed. On failure the error is stored on the source, the old
    blocks stay, and SyncFailed is raised; the caller commits either way.
    """
    now = utcnow()
    if source.kind is SourceKind.MANUAL:
        # Typed in by hand: nothing to expand, the blocks themselves are the source.
        return SyncChanges(0, 0, 0, 0, False)
    start, end = sync_window(now)
    source.last_attempt_at = now
    try:
        skipped, truncated = 0, False
        if source.kind is SourceKind.TEMPLATE:
            intervals = _template_intervals(source, start, end)
        else:
            if source.kind is SourceKind.ICS_URL and download:
                await refresh_feed(source)
            intervals, skipped, truncated = _ics_intervals(source, start, end)
    except SyncFailed as error:
        source.last_sync_error = error.code
        logger.info("schedule_sync_failed", source_id=str(source.id), code=error.code)
        raise

    added, updated, removed = await _apply(session, source, intervals, start, end)
    changes = SyncChanges(added, updated, removed, skipped, truncated)
    source.last_synced_at = now
    source.last_sync_error = None
    source.last_sync_changes = changes.as_dict()
    await session.flush()
    logger.info("schedule_synced", source_id=str(source.id), **changes.as_dict())
    return changes


async def due_source_ids(session: AsyncSession, now: datetime | None = None) -> list[UUID]:
    """Feeds by link not tried for the sync interval; every other source once a day."""
    now = now or utcnow()
    feed_due = now - timedelta(minutes=get_settings().ics_sync_interval_minutes)
    daily_due = now - timedelta(days=1)
    never = ScheduleSource.last_attempt_at.is_(None)
    rows = await session.scalars(
        select(ScheduleSource.id)
        .where(
            ScheduleSource.kind != SourceKind.MANUAL,
            or_(
                never,
                and_(
                    ScheduleSource.kind == SourceKind.ICS_URL,
                    ScheduleSource.last_attempt_at < feed_due,
                ),
                and_(
                    ScheduleSource.kind != SourceKind.ICS_URL,
                    ScheduleSource.last_attempt_at < daily_due,
                ),
            ),
        )
        .order_by(ScheduleSource.last_attempt_at.nulls_first())
    )
    return list(rows)


async def sync_by_id(session: AsyncSession, source_id: UUID) -> SyncChanges | None:
    """Background sync of one source; failures are stored on the source, not raised."""
    source = await lock_source(session, source_id)
    if source is None:
        return None
    try:
        changes: SyncChanges | None = await sync_source(session, source)
    except SyncFailed:
        changes = None
    await session.commit()
    return changes
