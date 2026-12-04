"""Scheduling rules of a calendar and the free time they leave.

The engine itself is pure (app/domain/slots.py); here the busy blocks and rules of each
side are loaded and handed to it. Slots are computed on request and never stored: rules
and timetables change, and a week of two people is a few hundred intervals.
"""

from collections.abc import Sequence
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.domain.intervals import Interval
from app.domain.permissions import Action, TutoringFacts, can
from app.domain.rules import Person, Rule, RuleKind, Side
from app.domain.schedule import BusyInterval
from app.domain.slots import SlotQuery, explain, find_slots
from app.models import BusyBlock, ScheduleSource, SchedulingRule, StudentProfile, TutorStudent, User
from app.models.base import utcnow
from app.schemas.availability import (
    AvailabilityOut,
    AvailabilityRequest,
    SlotSearch,
    TutoringSlotParams,
)
from app.schemas.rules import RuleIn, RulesIn, place_ids, rule_of, to_domain
from app.services import audit, schedule, students
from app.services.access import require
from app.services.schedule import Calendar
from app.services.tutoring import tutoring_not_found

# Buffers and travel of blocks just outside the window reach into it; a lesson that is
# explained may also end after the window.
MARGIN = timedelta(days=1)


# Rules.


async def replace_rules(
    session: AsyncSession, actor: User, student_id: UUID | None, data: RulesIn
) -> Sequence[SchedulingRule]:
    """The editor sends the whole list; rules sent with their id are kept."""
    calendar = await schedule.calendar_for(session, actor, student_id, Action.CALENDAR_MANAGE)
    for rule in data.rules:
        for place_id in place_ids(rule):
            await schedule.require_place(session, calendar, place_id)

    current = {row.id: row for row in await schedule.calendar_rules(session, calendar)}
    kept = set()
    for position, rule in enumerate(data.rules):
        row = current.get(rule.id) if rule.id is not None else None
        if row is None:
            row = SchedulingRule(id=uuid4(), **schedule.owner_fields(calendar))
            session.add(row)
        row.kind = RuleKind(rule.kind)
        row.hard = rule.hard
        row.weight = rule.weight
        row.params = rule.params()
        row.position = position
        kept.add(row.id)
    for row_id, row in current.items():
        if row_id not in kept:
            await session.delete(row)

    owner_id = calendar.user_id or calendar.student_id
    assert owner_id is not None
    audit.record(
        session,
        actor_id=actor.id,
        action="scheduling_rules.replaced",
        entity_type="calendar",
        entity_id=owner_id,
        on_behalf_of_student_id=calendar.student_id,
        data={"kinds": [rule.kind for rule in data.rules]},
    )
    await session.commit()
    return await schedule.calendar_rules(session, calendar)


def _saved(rows: Sequence[SchedulingRule]) -> list[Rule]:
    # Rules are numbered by position: reasons point the editor to the rule by its number.
    return [to_domain(rule_of(row), str(index)) for index, row in enumerate(rows)]


def _drafts(rules: Sequence[RuleIn]) -> list[Rule]:
    return [to_domain(rule, str(index)) for index, rule in enumerate(rules)]


# The people a lesson needs.


async def _person(
    session: AsyncSession, calendar: Calendar, side: Side, window: Interval, rules: list[Rule]
) -> Person:
    rows = await session.scalars(
        select(BusyBlock)
        .join(ScheduleSource, BusyBlock.source_id == ScheduleSource.id)
        .where(
            calendar.where(ScheduleSource),
            BusyBlock.starts_at < window.end + MARGIN,
            BusyBlock.ends_at > window.start - MARGIN,
        )
        .order_by(BusyBlock.starts_at, BusyBlock.id)
    )
    busy = tuple(
        BusyInterval(
            key=row.occurrence_key,
            starts_at=row.starts_at,
            ends_at=row.ends_at,
            title=row.title,
            place_id=row.place_id,
            location=row.location,
            online=row.online,
        )
        for row in rows
    )
    # Booked lessons join in stage 4.
    return Person(side, calendar.timezone, busy=busy, rules=tuple(rules))


async def _tutoring(
    session: AsyncSession, actor: User, tutoring_id: UUID
) -> tuple[TutorStudent, StudentProfile]:
    tutoring = await session.get(TutorStudent, tutoring_id)
    if tutoring is None:
        raise tutoring_not_found()
    student = await students.load_student(session, tutoring.student_id)
    assert student is not None
    resource = TutoringFacts(tutor_id=tutoring.tutor_id, student=students.facts_for(student))
    require(
        actor.id,
        Action.TUTORING_SLOTS,
        resource,
        visible=can(actor.id, Action.TUTORING_VIEW, resource),
        not_found=tutoring_not_found(),
    )
    return tutoring, student


async def _student(
    session: AsyncSession, actor: User, student: StudentProfile, window: Interval
) -> Person:
    calendar = await schedule.calendar_of_student(session, actor, student)
    rules = _saved(await schedule.calendar_rules(session, calendar))
    return await _person(session, calendar, Side.PARTNER, window, rules)


def _search(search: SlotSearch, timezone: str, people: list[Person]) -> AvailabilityOut:
    now = utcnow()
    query = SlotQuery(
        window=search.window,
        duration=search.duration,
        lesson_format=search.format,
        timezone=timezone,
        step=timedelta(minutes=search.step_minutes),
        now=now,
    )
    verdict = None
    if search.explain_at is not None:
        verdict = explain(search.explain_at, search.duration, search.format, people, now=now)
    return AvailabilityOut.of(find_slots(query, people), search, timezone, verdict)


async def calendar_availability(
    session: AsyncSession, actor: User, student_id: UUID | None, data: AvailabilityRequest
) -> AvailabilityOut:
    """Free time of a calendar by its saved rules, or by the unsaved ones being edited."""
    calendar = await schedule.calendar_for(session, actor, student_id, Action.CALENDAR_VIEW)
    if data.rules is not None:
        rules = _drafts(data.rules)
    else:
        rules = _saved(await schedule.calendar_rules(session, calendar))
    people = [await _person(session, calendar, Side.OWN, data.window, rules)]
    if data.tutoring_id is not None:
        if student_id is not None:
            raise AppError(
                "own_calendar_only",
                "A student can be added only to your own calendar",
                status_code=422,
            )
        _, student = await _tutoring(session, actor, data.tutoring_id)
        people.append(await _student(session, actor, student, data.window))
    return _search(data, calendar.timezone, people)


async def tutoring_slots(
    session: AsyncSession, actor: User, tutoring_id: UUID, params: TutoringSlotParams
) -> AvailabilityOut:
    """Slots of the tutor with this student, by the saved rules of both."""
    tutoring, student = await _tutoring(session, actor, tutoring_id)
    search = params.with_defaults(tutoring.duration_minutes, tutoring.lesson_format)
    calendar = schedule.own_calendar(actor)
    rules = _saved(await schedule.calendar_rules(session, calendar))
    people = [
        await _person(session, calendar, Side.OWN, search.window, rules),
        await _student(session, actor, student, search.window),
    ]
    return _search(search, calendar.timezone, people)
