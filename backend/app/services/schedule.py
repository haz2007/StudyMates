"""Busy-time scenarios: whose calendar, places, schedule sources, busy blocks.

A calendar is addressed by the viewer: their own (no `student_id`) or a student's. A
student with an account owns their calendar as a user; a child without an account owns
it through the student profile. Permissions come from `CalendarFacts` in the policy.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import status
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.domain.ics import calendar_name, parse_calendar
from app.domain.permissions import CALENDAR_ACTIONS, Action, CalendarFacts, can
from app.integrations.ics_fetch import IcsFetchError, normalize_url
from app.models import (
    BusyBlock,
    Place,
    ScheduleBreak,
    ScheduleSource,
    SchedulingRule,
    SourceKind,
    StudentProfile,
    TemplateEntry,
    User,
)
from app.models.base import utcnow
from app.schemas.schedule import (
    BusyBlockIn,
    IcsSourceCreate,
    PlaceIn,
    PlaceUpdate,
    SourceUpdate,
    TemplateIn,
    TemplateSourceCreate,
)
from app.services import audit, students
from app.services.access import require
from app.services.schedule_sync import (
    SyncChanges,
    SyncFailed,
    check_ics,
    decode_feed,
    load_source_query,
    lock_source,
    refresh_feed,
    sync_source,
    with_template,
)

MAX_SOURCES = 10
MAX_PLACES = 50
# A feed by link is not re-downloaded on request more often than this.
MIN_SECONDS_BETWEEN_DOWNLOADS = 60


def place_not_found() -> NotFoundError:
    return NotFoundError("place_not_found", "Place not found")


def source_not_found() -> NotFoundError:
    return NotFoundError("schedule_source_not_found", "Schedule source not found")


def sync_error(error: SyncFailed) -> AppError:
    return AppError(
        f"ics_{error.code}",
        error.message,
        details={"status": error.status} if error.status else None,
    )


@dataclass(frozen=True)
class Calendar:
    user_id: UUID | None
    student_id: UUID | None
    timezone: str
    facts: CalendarFacts

    def where(
        self, model: type[Place] | type[ScheduleSource] | type[SchedulingRule]
    ) -> ColumnElement[bool]:
        if self.user_id is not None:
            return model.user_id == self.user_id
        return model.student_id == self.student_id

    def allowed_actions(self, actor_id: UUID) -> list[Action]:
        return [action for action in CALENDAR_ACTIONS if can(actor_id, action, self.facts)]

    def can_manage(self, actor_id: UUID) -> bool:
        return can(actor_id, Action.CALENDAR_MANAGE, self.facts)


def own_calendar(actor: User) -> Calendar:
    return Calendar(actor.id, None, actor.timezone, CalendarFacts(owner_user_id=actor.id))


def child_timezone(student: StudentProfile, fallback: str) -> str:
    """A child without an account lives where the parent in charge does.
    Expects `guardian_links` with `guardian` to be loaded."""
    facts = students.facts_for(student)
    for link in student.guardian_links:
        if link.guardian_id in facts.manager_ids:
            return link.guardian.timezone
    return fallback


async def calendar_of_student(
    session: AsyncSession, actor: User, student: StudentProfile
) -> Calendar:
    facts = students.facts_for(student)
    if student.user_id is None:
        timezone = child_timezone(student, actor.timezone)
        return Calendar(None, student.id, timezone, CalendarFacts(None, facts))
    owner = await session.get(User, student.user_id)
    assert owner is not None
    return Calendar(owner.id, None, owner.timezone, CalendarFacts(owner.id, facts))


def _require(actor: User, calendar: Calendar, action: Action, not_found: NotFoundError) -> Calendar:
    visible = can(actor.id, Action.CALENDAR_VIEW, calendar.facts)
    require(actor.id, action, calendar.facts, visible=visible, not_found=not_found)
    return calendar


async def calendar_for(
    session: AsyncSession, actor: User, student_id: UUID | None, action: Action
) -> Calendar:
    if student_id is None:
        return own_calendar(actor)
    student = await students.load_student(session, student_id)
    if student is None:
        raise students.student_not_found()
    calendar = await calendar_of_student(session, actor, student)
    return _require(actor, calendar, action, students.student_not_found())


async def _calendar_of(
    session: AsyncSession,
    actor: User,
    row: Place | ScheduleSource,
    action: Action,
    not_found: NotFoundError,
) -> Calendar:
    if row.user_id == actor.id:
        return own_calendar(actor)
    if row.student_id is not None:
        student = await students.load_student(session, row.student_id)
    else:
        student_id = await session.scalar(
            select(StudentProfile.id).where(StudentProfile.user_id == row.user_id)
        )
        student = await students.load_student(session, student_id) if student_id else None
    if student is None:
        # Someone else's own calendar (a tutor's): not visible at all.
        raise not_found
    return _require(actor, await calendar_of_student(session, actor, student), action, not_found)


def owner_fields(calendar: Calendar) -> dict[str, Any]:
    return {"user_id": calendar.user_id, "student_id": calendar.student_id}


def _audit(
    session: AsyncSession,
    actor: User,
    calendar: Calendar,
    action: str,
    entity_type: str,
    entity_id: UUID,
    data: dict[str, Any] | None = None,
) -> None:
    audit.record(
        session,
        actor_id=actor.id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        on_behalf_of_student_id=calendar.student_id,
        data=data,
    )


# Calendar overview and busy blocks.


async def calendar_rules(session: AsyncSession, calendar: Calendar) -> Sequence[SchedulingRule]:
    rows = await session.scalars(
        select(SchedulingRule)
        .where(calendar.where(SchedulingRule))
        .order_by(SchedulingRule.position, SchedulingRule.created_at)
    )
    return rows.all()


@dataclass(frozen=True)
class CalendarView:
    calendar: Calendar
    sources: Sequence[ScheduleSource]
    places: Sequence[Place]
    rules: Sequence[SchedulingRule]
    subjects: Sequence[str]


async def get_calendar(session: AsyncSession, actor: User, student_id: UUID | None) -> CalendarView:
    calendar = await calendar_for(session, actor, student_id, Action.CALENDAR_VIEW)
    sources = await session.scalars(
        select(ScheduleSource)
        .where(calendar.where(ScheduleSource))
        .options(*with_template())
        .order_by(ScheduleSource.created_at)
    )
    places = await session.scalars(
        select(Place).where(calendar.where(Place)).order_by(Place.created_at)
    )
    subjects = await session.scalars(
        select(BusyBlock.title)
        .distinct()
        .join(ScheduleSource, BusyBlock.source_id == ScheduleSource.id)
        .where(calendar.where(ScheduleSource), BusyBlock.title != "")
        .order_by(BusyBlock.title)
    )
    return CalendarView(
        calendar,
        sources.all(),
        places.all(),
        await calendar_rules(session, calendar),
        subjects.all(),
    )


async def list_busy(
    session: AsyncSession,
    actor: User,
    student_id: UUID | None,
    start: datetime,
    end: datetime,
) -> Sequence[BusyBlock]:
    calendar = await calendar_for(session, actor, student_id, Action.CALENDAR_VIEW)
    rows = await session.scalars(
        select(BusyBlock)
        .join(ScheduleSource, BusyBlock.source_id == ScheduleSource.id)
        .where(calendar.where(ScheduleSource), BusyBlock.starts_at < end, BusyBlock.ends_at > start)
        .order_by(BusyBlock.starts_at, BusyBlock.id)
    )
    return rows.all()


# Places.


async def require_place(session: AsyncSession, calendar: Calendar, place_id: UUID | None) -> None:
    """A source or an entry may only point to a place of the same calendar."""
    if place_id is None:
        return
    place = await session.get(Place, place_id)
    if place is None or (place.user_id, place.student_id) != (
        calendar.user_id,
        calendar.student_id,
    ):
        raise AppError("place_not_found", "Place not found", status_code=422)


async def create_place(
    session: AsyncSession, actor: User, student_id: UUID | None, data: PlaceIn
) -> Place:
    calendar = await calendar_for(session, actor, student_id, Action.CALENDAR_MANAGE)
    count = await session.scalar(
        select(func.count()).select_from(Place).where(calendar.where(Place))
    )
    if (count or 0) >= MAX_PLACES:
        raise ConflictError("too_many_places", f"At most {MAX_PLACES} places")
    place = Place(name=data.name, address=data.address or None, **owner_fields(calendar))
    session.add(place)
    await session.flush()
    _audit(session, actor, calendar, "place.created", "place", place.id, {"name": data.name})
    await session.commit()
    return place


async def _managed_place(
    session: AsyncSession, actor: User, place_id: UUID
) -> tuple[Place, Calendar]:
    place = await session.get(Place, place_id)
    if place is None:
        raise place_not_found()
    calendar = await _calendar_of(session, actor, place, Action.CALENDAR_MANAGE, place_not_found())
    return place, calendar


async def update_place(
    session: AsyncSession, actor: User, place_id: UUID, data: PlaceUpdate
) -> Place:
    place, calendar = await _managed_place(session, actor, place_id)
    if data.name is not None:
        place.name = data.name
    if "address" in data.model_fields_set:
        place.address = data.address or None
    _audit(
        session,
        actor,
        calendar,
        "place.updated",
        "place",
        place.id,
        {"fields": sorted(data.model_fields_set)},
    )
    await session.commit()
    return place


async def delete_place(session: AsyncSession, actor: User, place_id: UUID) -> None:
    place, calendar = await _managed_place(session, actor, place_id)
    await session.delete(place)
    _audit(session, actor, calendar, "place.deleted", "place", place_id)
    await session.commit()


# Schedule sources.


async def _check_source_limit(session: AsyncSession, calendar: Calendar) -> None:
    count = await session.scalar(
        select(func.count())
        .select_from(ScheduleSource)
        .where(calendar.where(ScheduleSource), ScheduleSource.kind != SourceKind.MANUAL)
    )
    if (count or 0) >= MAX_SOURCES:
        raise ConflictError("too_many_sources", f"At most {MAX_SOURCES} schedule sources")


async def _reload(session: AsyncSession, source_id: UUID) -> ScheduleSource:
    source = await session.scalar(load_source_query(source_id))
    assert source is not None
    return source


async def _set_template(
    session: AsyncSession, calendar: Calendar, source: ScheduleSource, data: TemplateIn
) -> None:
    """Replace the term, breaks and entries; entries sent with their id are kept."""
    for entry_data in data.entries:
        await require_place(session, calendar, entry_data.place_id)
    source.term_start = data.term_start
    source.term_end = data.term_end
    source.parity_anchor = data.parity_anchor or data.term_start

    current = {entry.id: entry for entry in source.entries}
    entries = []
    for entry_data in data.entries:
        fields = entry_data.model_dump(exclude={"id"})
        entry = current.get(entry_data.id) if entry_data.id else None
        if entry is None:
            entry = TemplateEntry(**fields)
        else:
            for name, value in fields.items():
                setattr(entry, name, value)
        entries.append(entry)
    source.entries = entries
    source.breaks = [ScheduleBreak(**pause.model_dump()) for pause in data.breaks]


async def _sync_or_raise(
    session: AsyncSession, source: ScheduleSource, *, download: bool
) -> SyncChanges:
    locked = await lock_source(session, source.id)
    assert locked is not None
    try:
        return await sync_source(session, locked, download=download)
    except SyncFailed as error:
        await session.commit()  # keep the error on the source
        raise sync_error(error) from error


async def create_template_source(
    session: AsyncSession, actor: User, student_id: UUID | None, data: TemplateSourceCreate
) -> tuple[ScheduleSource, Calendar]:
    calendar = await calendar_for(session, actor, student_id, Action.CALENDAR_MANAGE)
    await _check_source_limit(session, calendar)
    await require_place(session, calendar, data.default_place_id)
    source = ScheduleSource(
        kind=SourceKind.TEMPLATE,
        name=data.name,
        timezone=data.timezone or calendar.timezone,
        default_place_id=data.default_place_id,
        entries=[],
        breaks=[],
        **owner_fields(calendar),
    )
    await _set_template(session, calendar, source, data)
    session.add(source)
    await session.flush()
    changes = await sync_source(session, source)
    _audit(
        session,
        actor,
        calendar,
        "schedule_source.created",
        "schedule_source",
        source.id,
        {"kind": source.kind.value, **changes.as_dict()},
    )
    await session.commit()
    return await _reload(session, source.id), calendar


async def create_ics_source(
    session: AsyncSession, actor: User, student_id: UUID | None, data: IcsSourceCreate
) -> tuple[ScheduleSource, Calendar]:
    """The feed is downloaded and checked first: a bad link is rejected, nothing is saved."""
    calendar = await calendar_for(session, actor, student_id, Action.CALENDAR_MANAGE)
    await _check_source_limit(session, calendar)
    await require_place(session, calendar, data.default_place_id)
    source = ScheduleSource(
        kind=SourceKind.ICS_URL if data.url is not None else SourceKind.ICS_FILE,
        name=data.name or "",
        timezone=data.timezone or calendar.timezone,
        default_place_id=data.default_place_id,
        entries=[],
        breaks=[],
        **owner_fields(calendar),
    )
    try:
        if data.url is not None:
            try:
                source.ics_url = normalize_url(data.url)
            except IcsFetchError as error:
                raise SyncFailed(error.code, error.message) from error
            await refresh_feed(source)
        else:
            assert data.content is not None
            source.ics_content = decode_feed(data.content.encode())
            check_ics(source.ics_content)
    except SyncFailed as error:
        raise sync_error(error) from error
    if not source.name:
        source.name = _feed_name(source.ics_content) or (
            "Календарь по ссылке" if data.url else "Импорт из файла"
        )
    session.add(source)
    await session.flush()
    try:
        changes = await sync_source(session, source, download=False)
    except SyncFailed as error:
        await session.rollback()
        raise sync_error(error) from error
    _audit(
        session,
        actor,
        calendar,
        "schedule_source.created",
        "schedule_source",
        source.id,
        {"kind": source.kind.value, **changes.as_dict()},
    )
    await session.commit()
    return await _reload(session, source.id), calendar


def _feed_name(content: str | None) -> str | None:
    if content is None:
        return None
    name = calendar_name(parse_calendar(content))
    return name[:100] if name else None


async def _managed_source(
    session: AsyncSession, actor: User, source_id: UUID, action: Action = Action.CALENDAR_MANAGE
) -> tuple[ScheduleSource, Calendar]:
    source = await session.scalar(load_source_query(source_id))
    if source is None:
        raise source_not_found()
    calendar = await _calendar_of(session, actor, source, action, source_not_found())
    return source, calendar


async def replace_template(
    session: AsyncSession, actor: User, source_id: UUID, data: TemplateIn
) -> tuple[ScheduleSource, Calendar]:
    source, calendar = await _managed_source(session, actor, source_id)
    if source.kind is not SourceKind.TEMPLATE:
        raise ConflictError("not_a_template", "Only a weekly template has classes to edit")
    await _set_template(session, calendar, source, data)
    await session.flush()
    changes = await _sync_or_raise(session, source, download=False)
    _audit(
        session,
        actor,
        calendar,
        "schedule_source.template_updated",
        "schedule_source",
        source.id,
        changes.as_dict(),
    )
    await session.commit()
    return await _reload(session, source.id), calendar


async def update_source(
    session: AsyncSession, actor: User, source_id: UUID, data: SourceUpdate
) -> tuple[ScheduleSource, Calendar]:
    source, calendar = await _managed_source(session, actor, source_id)
    fields = data.model_fields_set
    if data.name is not None:
        source.name = data.name
    if data.timezone is not None:
        source.timezone = data.timezone
    if "default_place_id" in fields:
        await require_place(session, calendar, data.default_place_id)
        source.default_place_id = data.default_place_id
    await session.flush()
    if fields & {"timezone", "default_place_id"}:
        await _sync_or_raise(session, source, download=False)
    _audit(
        session,
        actor,
        calendar,
        "schedule_source.updated",
        "schedule_source",
        source.id,
        {"fields": sorted(fields)},
    )
    await session.commit()
    return await _reload(session, source.id), calendar


async def delete_source(session: AsyncSession, actor: User, source_id: UUID) -> None:
    source, calendar = await _managed_source(session, actor, source_id)
    await session.delete(source)
    _audit(session, actor, calendar, "schedule_source.deleted", "schedule_source", source_id)
    await session.commit()


async def sync_now(
    session: AsyncSession, actor: User, source_id: UUID
) -> tuple[ScheduleSource, Calendar]:
    source, calendar = await _managed_source(session, actor, source_id)
    if (
        source.kind is SourceKind.ICS_URL
        and source.last_attempt_at is not None
        and (utcnow() - source.last_attempt_at).total_seconds() < MIN_SECONDS_BETWEEN_DOWNLOADS
    ):
        raise AppError(
            "sync_too_often",
            "The calendar was updated less than a minute ago",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    changes = await _sync_or_raise(session, source, download=True)
    _audit(
        session,
        actor,
        calendar,
        "schedule_source.synced",
        "schedule_source",
        source.id,
        changes.as_dict(),
    )
    await session.commit()
    return await _reload(session, source.id), calendar


MANUAL_SOURCE_NAME = "Разовые дела"


def block_not_found() -> NotFoundError:
    return NotFoundError("busy_block_not_found", "Busy block not found")


async def add_busy_block(
    session: AsyncSession, actor: User, student_id: UUID | None, data: BusyBlockIn
) -> BusyBlock:
    """One-off busy time typed in by hand. The calendar's hand-made source is created on
    first use and does not count towards the limit of sources."""
    calendar = await calendar_for(session, actor, student_id, Action.CALENDAR_MANAGE)
    source = await session.scalar(
        select(ScheduleSource).where(
            calendar.where(ScheduleSource), ScheduleSource.kind == SourceKind.MANUAL
        )
    )
    if source is None:
        source = ScheduleSource(
            kind=SourceKind.MANUAL,
            name=MANUAL_SOURCE_NAME,
            timezone=calendar.timezone,
            entries=[],
            breaks=[],
            **owner_fields(calendar),
        )
        session.add(source)
        await session.flush()
    block_id = uuid4()
    block = BusyBlock(
        id=block_id,
        source_id=source.id,
        occurrence_key=f"manual:{block_id}",
        starts_at=data.starts_at,
        ends_at=data.ends_at,
        title=data.title or "Занят",
    )
    session.add(block)
    await session.flush()
    _audit(session, actor, calendar, "busy_block.created", "busy_block", block.id)
    await session.commit()
    return block


async def delete_busy_block(session: AsyncSession, actor: User, block_id: UUID) -> None:
    """Only blocks typed in by hand: imported classes change in their own source."""
    block = await session.get(BusyBlock, block_id)
    if block is None:
        raise block_not_found()
    source = await session.scalar(load_source_query(block.source_id))
    if source is None:
        raise block_not_found()
    calendar = await _calendar_of(session, actor, source, Action.CALENDAR_MANAGE, block_not_found())
    if source.kind is not SourceKind.MANUAL:
        raise ConflictError(
            "not_a_manual_block", "Only busy time added by hand can be removed here"
        )
    await session.delete(block)
    _audit(session, actor, calendar, "busy_block.deleted", "busy_block", block_id)
    await session.commit()
