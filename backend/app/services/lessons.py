"""Lessons: booking, confirming, rescheduling and cancelling (ADR 0010)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Select, and_, exists, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ConflictError, NotFoundError
from app.domain.intervals import Interval
from app.domain.permissions import Action, TutoringFacts, can
from app.domain.slots import explain
from app.models import (
    BusyBlock,
    Lesson,
    LessonFormat,
    LessonSeries,
    LessonStatus,
    ScheduleSource,
    StudentProfile,
    TutorProfile,
    TutorStudent,
    User,
)
from app.models.base import utcnow
from app.models.lesson import ACTIVE_STATUSES
from app.services import audit, availability, students
from app.services.access import require


@dataclass(frozen=True)
class LessonView:
    lesson: Lesson
    subject: str
    tutor_name: str
    student_name: str
    actions: list[Action]
    conflict: bool = False
    """Classes or other busy time of either side now overlap this lesson."""


def lesson_not_found() -> NotFoundError:
    return NotFoundError("lesson_not_found", "Lesson not found")


def _conflict() -> ColumnElement[bool]:
    """Busy time of the tutor or the student overlaps the lesson: classes moved onto it,
    a feed brought new events, someone closed that time by hand."""
    overlaps = and_(BusyBlock.starts_at < Lesson.ends_at, BusyBlock.ends_at > Lesson.starts_at)
    owners = or_(
        ScheduleSource.user_id == Lesson.tutor_id,
        ScheduleSource.student_id == Lesson.student_id,
        and_(
            StudentProfile.user_id.is_not(None),
            ScheduleSource.user_id == StudentProfile.user_id,
        ),
    )
    return exists().where(BusyBlock.source_id == ScheduleSource.id, owners, overlaps)


def _query() -> Select[Lesson, str, str, str, bool]:
    """A lesson with its subject, both names and whether busy time now overlaps it."""
    return (
        select(
            Lesson,
            TutorStudent.subject,
            User.full_name,
            StudentProfile.full_name,
            _conflict().label("conflict"),
        )
        .join(TutorStudent, TutorStudent.id == Lesson.tutoring_id)
        .join(User, User.id == Lesson.tutor_id)
        .join(StudentProfile, StudentProfile.id == Lesson.student_id)
    )


async def _facts(session: AsyncSession, lesson: Lesson) -> TutoringFacts:
    student = await students.load_student(session, lesson.student_id)
    assert student is not None
    return TutoringFacts(tutor_id=lesson.tutor_id, student=students.facts_for(student))


def _actions(actor: User, lesson: Lesson, facts: TutoringFacts) -> list[Action]:
    if lesson.status not in ACTIVE_STATUSES:
        return []
    actions = [Action.LESSON_BOOK] if can(actor.id, Action.LESSON_BOOK, facts) else []
    if lesson.status is LessonStatus.REQUESTED and can(actor.id, Action.LESSON_CONFIRM, facts):
        actions.append(Action.LESSON_CONFIRM)
    return actions


def _live(lesson: Lesson, conflict: bool) -> bool:
    """A conflict matters for a lesson still ahead that holds its time."""
    return bool(conflict) and lesson.status in ACTIVE_STATUSES and lesson.ends_at > utcnow()


async def _view(session: AsyncSession, actor: User, lesson_id: UUID) -> LessonView:
    row = (await session.execute(_query().where(Lesson.id == lesson_id))).one()
    lesson, subject, tutor_name, student_name, conflict = row
    await session.refresh(lesson)
    actions = _actions(actor, lesson, await _facts(session, lesson))
    return LessonView(lesson, subject, tutor_name, student_name, actions, _live(lesson, conflict))


async def get_lesson(session: AsyncSession, actor: User, lesson_id: UUID) -> LessonView:
    lesson = await session.get(Lesson, lesson_id)
    if lesson is None or not can(actor.id, Action.LESSON_VIEW, await _facts(session, lesson)):
        raise lesson_not_found()
    return await _view(session, actor, lesson_id)


async def set_meeting(
    session: AsyncSession, actor: User, lesson_id: UUID, url: str | None
) -> LessonView:
    lesson = await session.scalar(
        select(Lesson).where(Lesson.id == lesson_id, Lesson.tutor_id == actor.id).with_for_update()
    )
    if lesson is None:
        raise lesson_not_found()
    if lesson.lesson_format is not LessonFormat.ONLINE or lesson.status not in ACTIVE_STATUSES:
        raise ConflictError("meeting_unavailable", "Meeting links are for active online lessons")
    if lesson.meeting_url != url:
        lesson.meeting_url = url
        audit.record(
            session,
            actor_id=actor.id,
            action="lesson.meeting_updated",
            entity_type="lesson",
            entity_id=lesson.id,
            data={"has_link": url is not None},
        )
        await session.commit()
    return await _view(session, actor, lesson_id)


async def _lesson_for(
    session: AsyncSession, actor: User, lesson_id: UUID, action: Action
) -> Lesson:
    lesson = await session.scalar(select(Lesson).where(Lesson.id == lesson_id).with_for_update())
    if lesson is None:
        raise lesson_not_found()
    facts = await _facts(session, lesson)
    require(
        actor.id,
        action,
        facts,
        visible=can(actor.id, Action.LESSON_VIEW, facts),
        not_found=lesson_not_found(),
    )
    return lesson


async def _check_free(
    session: AsyncSession,
    actor: User,
    tutoring: TutorStudent,
    student: StudentProfile,
    starts_at: datetime,
    duration: timedelta,
    lesson_format: LessonFormat,
    *,
    exclude: UUID | None = None,
) -> None:
    """The server checks the time itself: both sides' busy time, lessons and saved rules."""
    now = utcnow()
    if starts_at <= now:
        raise AppError(
            "lesson_in_past",
            "A lesson can only be booked ahead",
            status_code=422,
        )
    window = Interval(starts_at, starts_at + duration)
    people, _ = await availability.lesson_sides(
        session, actor, tutoring, student, window, exclude_lesson=exclude
    )
    if not explain(starts_at, duration, lesson_format, people, now=now).available:
        raise ConflictError("slot_unavailable", "This time is not free for both")


async def _status_for(session: AsyncSession, actor: User, tutor_id: UUID) -> LessonStatus:
    """The tutor's own lessons are confirmed; others wait unless the tutor confirms all."""
    if actor.id == tutor_id:
        return LessonStatus.CONFIRMED
    auto = await session.scalar(
        select(TutorProfile.auto_confirm).where(TutorProfile.user_id == tutor_id)
    )
    return LessonStatus.CONFIRMED if auto else LessonStatus.REQUESTED


async def _flush(session: AsyncSession) -> None:
    """The overlap constraints are the last word: of two bookings at once, one gets 409."""
    try:
        await session.flush()
    except IntegrityError as error:
        await session.rollback()
        if "_overlap" in str(error.orig):
            raise ConflictError("slot_taken", "This time has just been booked") from error
        raise


def _audit(session: AsyncSession, actor: User, lesson: Lesson, action: str, **data: object) -> None:
    audit.record(
        session,
        actor_id=actor.id,
        action=action,
        entity_type="lesson",
        entity_id=lesson.id,
        on_behalf_of_student_id=lesson.student_id,
        data={"status": lesson.status.value, **data},
    )


async def book(
    session: AsyncSession, actor: User, tutoring_id: UUID, starts_at: datetime
) -> LessonView:
    tutoring, student = await availability.load_tutoring(
        session, actor, tutoring_id, Action.LESSON_BOOK
    )
    duration = timedelta(minutes=tutoring.duration_minutes)
    await _check_free(
        session, actor, tutoring, student, starts_at, duration, tutoring.lesson_format
    )
    lesson = Lesson(
        tutoring_id=tutoring.id,
        tutor_id=tutoring.tutor_id,
        student_id=tutoring.student_id,
        starts_at=starts_at,
        ends_at=starts_at + duration,
        lesson_format=tutoring.lesson_format,
        status=await _status_for(session, actor, tutoring.tutor_id),
        price_kopecks=tutoring.price_kopecks,
        created_by_id=actor.id,
    )
    session.add(lesson)
    await _flush(session)
    _audit(session, actor, lesson, "lesson.booked")
    await session.commit()
    return await _view(session, actor, lesson.id)


async def confirm(session: AsyncSession, actor: User, lesson_id: UUID) -> LessonView:
    lesson = await _lesson_for(session, actor, lesson_id, Action.LESSON_CONFIRM)
    if lesson.status is not LessonStatus.REQUESTED:
        raise ConflictError("lesson_not_requested", "Only a requested lesson can be confirmed")
    lesson.status = LessonStatus.CONFIRMED
    _audit(session, actor, lesson, "lesson.confirmed")
    await session.commit()
    return await _view(session, actor, lesson.id)


async def cancel(session: AsyncSession, actor: User, lesson_id: UUID, reason: str) -> LessonView:
    """Either side cancels; the tutor cancelling a request declines it. A confirmed lesson
    cancelled by the student's side too close to its start is a late cancellation."""
    lesson = await _lesson_for(session, actor, lesson_id, Action.LESSON_BOOK)
    if lesson.status not in ACTIVE_STATUSES:
        raise ConflictError("lesson_not_active", "This lesson is already over or cancelled")
    now = utcnow()
    late = False
    if actor.id != lesson.tutor_id and lesson.status is LessonStatus.CONFIRMED:
        hours = await session.scalar(
            select(TutorProfile.late_cancel_hours).where(TutorProfile.user_id == lesson.tutor_id)
        )
        late = lesson.starts_at - now < timedelta(hours=hours or 0)
    lesson.status = LessonStatus.CANCELLED
    lesson.cancelled_by_id = actor.id
    lesson.cancelled_at = now
    lesson.cancel_reason = reason or None
    lesson.late_cancellation = late
    _audit(session, actor, lesson, "lesson.cancelled", late=late)
    await session.commit()
    return await _view(session, actor, lesson.id)


async def reschedule(
    session: AsyncSession, actor: User, lesson_id: UUID, starts_at: datetime
) -> LessonView:
    """A new time, checked like a booking; moved by the student's side, it waits for the
    tutor again."""
    lesson = await _lesson_for(session, actor, lesson_id, Action.LESSON_BOOK)
    if lesson.status not in ACTIVE_STATUSES:
        raise ConflictError("lesson_not_active", "This lesson is already over or cancelled")
    student = await students.load_student(session, lesson.student_id)
    assert student is not None
    duration = lesson.ends_at - lesson.starts_at
    tutoring = await session.get(TutorStudent, lesson.tutoring_id)
    assert tutoring is not None
    await _check_free(
        session,
        actor,
        tutoring,
        student,
        starts_at,
        duration,
        lesson.lesson_format,
        exclude=lesson.id,
    )
    lesson.starts_at = starts_at
    lesson.ends_at = starts_at + duration
    lesson.status = await _status_for(session, actor, lesson.tutor_id)
    await _flush(session)
    _audit(session, actor, lesson, "lesson.rescheduled")
    await session.commit()
    return await _view(session, actor, lesson.id)


async def list_lessons(
    session: AsyncSession,
    actor: User,
    start: datetime,
    end: datetime,
    student_id: UUID | None = None,
) -> Sequence[LessonView]:
    """Your lessons as a tutor and as a student, or one student's lessons you may see."""
    query = _query().where(Lesson.starts_at < end, Lesson.ends_at > start)
    if student_id is not None:
        query = query.where(Lesson.student_id == student_id)
    else:
        own = select(StudentProfile.id).where(StudentProfile.user_id == actor.id)
        query = query.where(or_(Lesson.tutor_id == actor.id, Lesson.student_id.in_(own)))
    rows = (await session.execute(query.order_by(Lesson.starts_at, Lesson.id))).all()
    student_ids = list({row[0].student_id for row in rows})
    profiles = await students.load_students(session, student_ids)
    views: list[LessonView] = []
    for lesson, subject, tutor_name, student_name, conflict in rows:
        facts = TutoringFacts(
            tutor_id=lesson.tutor_id, student=students.facts_for(profiles[lesson.student_id])
        )
        # Another tutor of the student sees the timetable, not this tutor's lessons.
        if can(actor.id, Action.LESSON_VIEW, facts):
            actions = _actions(actor, lesson, facts)
            live = _live(lesson, conflict)
            views.append(LessonView(lesson, subject, tutor_name, student_name, actions, live))
    return views


@dataclass(frozen=True)
class SeriesResult:
    series_id: UUID
    booked: list[LessonView]
    skipped: list[tuple[datetime, str]]
    """Weeks left out, with the reason: `slot_unavailable` or `slot_taken`."""


async def book_series(
    session: AsyncSession, actor: User, tutoring_id: UUID, first_start: datetime, weeks: int
) -> SeriesResult:
    """The same weekday and wall-clock time for `weeks` weeks, by the booker's clock. Weeks
    that are not free for both are left out and reported; none free is a 409."""
    tutoring, student = await availability.load_tutoring(
        session, actor, tutoring_id, Action.LESSON_BOOK
    )
    if first_start <= utcnow():
        raise AppError("lesson_in_past", "A lesson can only be booked ahead", status_code=422)
    zone = ZoneInfo(actor.timezone)
    wall = first_start.astimezone(zone).replace(tzinfo=None)
    duration = timedelta(minutes=tutoring.duration_minutes)
    status = await _status_for(session, actor, tutoring.tutor_id)
    series = LessonSeries(
        tutoring_id=tutoring.id,
        tutor_id=tutoring.tutor_id,
        student_id=tutoring.student_id,
        first_date=wall.date(),
        weeks=weeks,
        timezone=actor.timezone,
        created_by_id=actor.id,
    )
    session.add(series)
    await session.flush()
    booked: list[UUID] = []
    skipped: list[tuple[datetime, str]] = []
    for week in range(weeks):
        start = (wall + timedelta(weeks=week)).replace(tzinfo=zone).astimezone(UTC)
        try:
            await _check_free(
                session, actor, tutoring, student, start, duration, tutoring.lesson_format
            )
        except ConflictError as error:
            skipped.append((start, error.code))
            continue
        lesson = Lesson(
            tutoring_id=tutoring.id,
            series_id=series.id,
            tutor_id=tutoring.tutor_id,
            student_id=tutoring.student_id,
            starts_at=start,
            ends_at=start + duration,
            lesson_format=tutoring.lesson_format,
            status=status,
            price_kopecks=tutoring.price_kopecks,
            created_by_id=actor.id,
        )
        try:
            async with session.begin_nested():
                session.add(lesson)
                await session.flush()
        except IntegrityError:
            skipped.append((start, "slot_taken"))
            continue
        booked.append(lesson.id)
    if not booked:
        await session.rollback()
        raise ConflictError("series_unavailable", "None of these weeks is free for both")
    audit.record(
        session,
        actor_id=actor.id,
        action="lesson_series.booked",
        entity_type="lesson_series",
        entity_id=series.id,
        on_behalf_of_student_id=series.student_id,
        data={"weeks": weeks, "booked": len(booked), "status": status.value},
    )
    await session.commit()
    views = [await _view(session, actor, lesson_id) for lesson_id in booked]
    return SeriesResult(series.id, views, skipped)


async def cancel_series(
    session: AsyncSession, actor: User, series_id: UUID, reason: str
) -> list[LessonView]:
    """Every lesson of the series still ahead and not cancelled; the past stays as it was."""
    series = await session.get(LessonSeries, series_id)
    if series is None:
        raise lesson_not_found()
    student = await students.load_student(session, series.student_id)
    assert student is not None
    facts = TutoringFacts(tutor_id=series.tutor_id, student=students.facts_for(student))
    require(
        actor.id,
        Action.LESSON_BOOK,
        facts,
        visible=can(actor.id, Action.LESSON_VIEW, facts),
        not_found=lesson_not_found(),
    )
    ids = (
        await session.scalars(
            select(Lesson.id)
            .where(
                Lesson.series_id == series_id,
                Lesson.status.in_(ACTIVE_STATUSES),
                Lesson.starts_at > utcnow(),
            )
            .order_by(Lesson.starts_at)
        )
    ).all()
    return [await cancel(session, actor, lesson_id, reason) for lesson_id in ids]
