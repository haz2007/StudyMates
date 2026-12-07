"""Lessons: book a time, confirm, reschedule, cancel (ADR 0010)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.core.errors import AppError
from app.schemas.availability import AvailabilityOut, TutoringSlotParams
from app.schemas.lessons import (
    LessonBookIn,
    LessonCancelIn,
    LessonOut,
    LessonRescheduleIn,
    SeriesBookIn,
    SeriesOut,
)
from app.schemas.schedule import check_busy_range
from app.services import availability, lessons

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
    parent. The tutor's busy time reaches the student's side without titles."""
    return await availability.booking_slots(session, user, tutoring_id, params)


@router.post("", status_code=status.HTTP_201_CREATED)
async def book_lesson(body: LessonBookIn, user: CurrentUser, session: SessionDep) -> LessonOut:
    """Book a lesson. The tutor's own booking is confirmed; a student's or a parent's waits
    for the tutor unless the tutor confirms bookings automatically. 409 `slot_unavailable`:
    the time is not free; 409 `slot_taken`: someone booked it a moment earlier."""
    return LessonOut.of(await lessons.book(session, user, body.tutoring_id, body.starts_at))


@router.post("/series", status_code=status.HTTP_201_CREATED)
async def book_series(body: SeriesBookIn, user: CurrentUser, session: SessionDep) -> SeriesOut:
    """Weekly lessons: the same weekday and time for 2 to 26 weeks. Weeks not free for both
    are left out and listed; 409 `series_unavailable` when none is free."""
    result = await lessons.book_series(session, user, body.tutoring_id, body.starts_at, body.weeks)
    return SeriesOut.of(result)


@router.post("/series/{series_id}/cancel")
async def cancel_series(
    series_id: UUID, body: LessonCancelIn, user: CurrentUser, session: SessionDep
) -> list[LessonOut]:
    """Cancel every lesson of the series still ahead."""
    views = await lessons.cancel_series(session, user, series_id, body.reason)
    return [LessonOut.of(view) for view in views]


@router.post("/{lesson_id}/confirm")
async def confirm_lesson(lesson_id: UUID, user: CurrentUser, session: SessionDep) -> LessonOut:
    return LessonOut.of(await lessons.confirm(session, user, lesson_id))


@router.post("/{lesson_id}/cancel")
async def cancel_lesson(
    lesson_id: UUID, body: LessonCancelIn, user: CurrentUser, session: SessionDep
) -> LessonOut:
    """The tutor cancelling a request declines it."""
    return LessonOut.of(await lessons.cancel(session, user, lesson_id, body.reason))


@router.post("/{lesson_id}/reschedule")
async def reschedule_lesson(
    lesson_id: UUID, body: LessonRescheduleIn, user: CurrentUser, session: SessionDep
) -> LessonOut:
    return LessonOut.of(await lessons.reschedule(session, user, lesson_id, body.starts_at))
