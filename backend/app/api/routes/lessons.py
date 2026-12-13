"""Lessons: book a time, confirm, reschedule, cancel (ADR 0010)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Query, status

from app.api.deps import CurrentUser, MailerDep, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.core.errors import AppError
from app.domain.permissions import Action, GuardianPermission, can
from app.models import LessonFormat, LessonStatus
from app.schemas.availability import AvailabilityOut, TutoringSlotParams
from app.schemas.lessons import (
    LessonBookIn,
    LessonCancelIn,
    LessonDetailOut,
    LessonMeetingIn,
    LessonOut,
    LessonRescheduleIn,
    SeriesBookIn,
    SeriesOut,
)
from app.schemas.schedule import check_busy_range
from app.services import availability, lessons, notifications, students

router = APIRouter(prefix="/lessons", tags=["lessons"], responses=ERROR_RESPONSES)


@router.get("")
async def list_lessons(
    user: CurrentUser,
    session: SessionDep,
    start: Annotated[datetime, Query(description="Inclusive, with a time zone")],
    end: Annotated[datetime, Query(description="Exclusive, at most 100 days after start")],
    student_id: Annotated[UUID | None, Query(description="One student's lessons")] = None,
) -> list[LessonOut]:
    """Lessons that overlap [start, end): yours as a tutor and as a student, or a student's."""
    try:
        check_busy_range(start, end)
    except ValueError as error:
        raise AppError("invalid_range", str(error), status_code=422) from error
    views = await lessons.list_lessons(session, user, start, end, student_id)
    return [LessonOut.of(view) for view in views]


@router.get("/slots/{tutoring_id}")
async def booking_slots(
    tutoring_id: UUID,
    params: Annotated[TutoringSlotParams, Query()],
    user: CurrentUser,
    session: SessionDep,
) -> AvailabilityOut:
    """When a lesson of this tutoring fits for both sides, for the tutor, the student or a
    parent. Students and parents receive availability without the reasons for closure."""
    return await availability.booking_slots(session, user, tutoring_id, params)


def _notify(
    background: BackgroundTasks, mailer: MailerDep, user: CurrentUser, view: lessons.LessonView
) -> None:
    background.add_task(
        notifications.notify_participants,
        mailer,
        view.lesson.student_id,
        view.lesson.tutor_id,
        user.id,
        GuardianPermission.SCHEDULE,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def book_lesson(
    body: LessonBookIn,
    user: CurrentUser,
    session: SessionDep,
    background: BackgroundTasks,
    mailer: MailerDep,
) -> LessonOut:
    """Book a lesson. The tutor's own booking is confirmed; a student's or a parent's waits
    for the tutor unless the tutor confirms bookings automatically. 409 `slot_unavailable`:
    the time is not free; 409 `slot_taken`: someone booked it a moment earlier."""
    view = await lessons.book(session, user, body.tutoring_id, body.starts_at)
    _notify(background, mailer, user, view)
    return LessonOut.of(view)


@router.post("/series", status_code=status.HTTP_201_CREATED)
async def book_series(
    body: SeriesBookIn,
    user: CurrentUser,
    session: SessionDep,
    background: BackgroundTasks,
    mailer: MailerDep,
) -> SeriesOut:
    """Weekly lessons: the same weekday and time for 2 to 26 weeks. Weeks not free for both
    are left out and listed, 409 `series_unavailable` when none is free."""
    result = await lessons.book_series(session, user, body.tutoring_id, body.starts_at, body.weeks)
    if result.booked:
        _notify(background, mailer, user, result.booked[0])
    return SeriesOut.of(result)


@router.post("/series/{series_id}/cancel")
async def cancel_series(
    series_id: UUID,
    body: LessonCancelIn,
    user: CurrentUser,
    session: SessionDep,
    background: BackgroundTasks,
    mailer: MailerDep,
) -> list[LessonOut]:
    """Cancel every lesson of the series still ahead."""
    views = await lessons.cancel_series(session, user, series_id, body.reason)
    if views:
        _notify(background, mailer, user, views[0])
    return [LessonOut.of(view) for view in views]


@router.post("/{lesson_id}/confirm")
async def confirm_lesson(
    lesson_id: UUID,
    user: CurrentUser,
    session: SessionDep,
    background: BackgroundTasks,
    mailer: MailerDep,
) -> LessonOut:
    view = await lessons.confirm(session, user, lesson_id)
    _notify(background, mailer, user, view)
    return LessonOut.of(view)


@router.post("/{lesson_id}/cancel")
async def cancel_lesson(
    lesson_id: UUID,
    body: LessonCancelIn,
    user: CurrentUser,
    session: SessionDep,
    background: BackgroundTasks,
    mailer: MailerDep,
) -> LessonOut:
    """The tutor cancelling a request declines it."""
    view = await lessons.cancel(session, user, lesson_id, body.reason)
    _notify(background, mailer, user, view)
    return LessonOut.of(view)


@router.post("/{lesson_id}/reschedule")
async def reschedule_lesson(
    lesson_id: UUID,
    body: LessonRescheduleIn,
    user: CurrentUser,
    session: SessionDep,
    background: BackgroundTasks,
    mailer: MailerDep,
) -> LessonOut:
    view = await lessons.reschedule(session, user, lesson_id, body.starts_at)
    _notify(background, mailer, user, view)
    return LessonOut.of(view)


async def _detail(
    view: lessons.LessonView, user: CurrentUser, session: SessionDep
) -> LessonDetailOut:
    lesson = view.lesson
    active_online = lesson.lesson_format is LessonFormat.ONLINE and lesson.status in {
        LessonStatus.REQUESTED,
        LessonStatus.CONFIRMED,
    }
    tutor = lesson.tutor_id == user.id
    _, facts = await students.get_student_for(session, user.id, lesson.student_id)
    return LessonDetailOut(
        lesson=LessonOut.of(view),
        meeting_url=lesson.meeting_url
        if active_online and (tutor or lesson.status is LessonStatus.CONFIRMED)
        else None,
        can_edit_meeting=tutor and active_online,
        can_view_homework=can(user.id, Action.STUDENT_HOMEWORK, facts),
    )


@router.get("/{lesson_id}")
async def lesson_detail(lesson_id: UUID, user: CurrentUser, session: SessionDep) -> LessonDetailOut:
    return await _detail(await lessons.get_lesson(session, user, lesson_id), user, session)


@router.put("/{lesson_id}/meeting")
async def update_meeting(
    lesson_id: UUID, body: LessonMeetingIn, user: CurrentUser, session: SessionDep
) -> LessonDetailOut:
    url = str(body.url) if body.url else None
    return await _detail(await lessons.set_meeting(session, user, lesson_id, url), user, session)
