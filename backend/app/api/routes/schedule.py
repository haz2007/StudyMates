"""Busy time. Without `student_id` the endpoints work with the current user's own calendar;
with it, with a student's calendar (as far as the policy allows)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.api.errors import ERROR_RESPONSES
from app.core.errors import AppError
from app.models import ScheduleSource, User
from app.schemas.availability import AvailabilityOut, AvailabilityRequest
from app.schemas.rules import RuleIn, RulesIn, rule_of
from app.schemas.schedule import (
    BusyBlockIn,
    BusyBlockOut,
    CalendarOut,
    IcsSourceCreate,
    PlaceIn,
    PlaceOut,
    PlaceUpdate,
    SourceOut,
    SourceUpdate,
    TemplateIn,
    TemplateSourceCreate,
    check_busy_range,
)
from app.services import availability, schedule
from app.services.schedule import Calendar

router = APIRouter(prefix="/schedule", tags=["schedule"], responses=ERROR_RESPONSES)

StudentQuery = Annotated[UUID | None, Query(description="A student's calendar instead of your own")]


def _source_out(source: ScheduleSource, calendar: Calendar, user: User) -> SourceOut:
    return SourceOut.of(source, can_manage=calendar.can_manage(user.id))


@router.get("")
async def get_calendar(
    user: CurrentUser, session: SessionDep, student_id: StudentQuery = None
) -> CalendarOut:
    """Sources, places, rules and what the current user may do with this calendar."""
    view = await schedule.get_calendar(session, user, student_id)
    calendar = view.calendar
    return CalendarOut(
        user_id=calendar.user_id,
        student_id=calendar.student_id,
        timezone=calendar.timezone,
        allowed_actions=calendar.allowed_actions(user.id),
        sources=[_source_out(source, calendar, user) for source in view.sources],
        places=[PlaceOut.of(place) for place in view.places],
        rules=[rule_of(rule) for rule in view.rules],
        subjects=list(view.subjects),
    )


@router.get("/busy")
async def list_busy(
    user: CurrentUser,
    session: SessionDep,
    start: Annotated[datetime, Query(description="Inclusive, with a time zone")],
    end: Annotated[datetime, Query(description="Exclusive, at most 100 days after start")],
    student_id: StudentQuery = None,
) -> list[BusyBlockOut]:
    """Busy blocks that overlap [start, end)."""
    try:
        check_busy_range(start, end)
    except ValueError as error:
        raise AppError("invalid_range", str(error), status_code=422) from error
    blocks = await schedule.list_busy(session, user, student_id, start, end)
    return [BusyBlockOut.of(block) for block in blocks]


@router.post("/blocks", status_code=status.HTTP_201_CREATED)
async def add_busy_block(
    body: BusyBlockIn, user: CurrentUser, session: SessionDep, student_id: StudentQuery = None
) -> BusyBlockOut:
    """Busy time typed in by hand («к врачу во вторник»): closes the time for lessons."""
    return BusyBlockOut.of(await schedule.add_busy_block(session, user, student_id, body))


@router.delete("/blocks/{block_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_busy_block(block_id: UUID, user: CurrentUser, session: SessionDep) -> Response:
    """Removes busy time added by hand; imported classes are refused."""
    await schedule.delete_busy_block(session, user, block_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/places", status_code=status.HTTP_201_CREATED)
async def create_place(
    body: PlaceIn, user: CurrentUser, session: SessionDep, student_id: StudentQuery = None
) -> PlaceOut:
    return PlaceOut.of(await schedule.create_place(session, user, student_id, body))


@router.patch("/places/{place_id}")
async def update_place(
    place_id: UUID, body: PlaceUpdate, user: CurrentUser, session: SessionDep
) -> PlaceOut:
    return PlaceOut.of(await schedule.update_place(session, user, place_id, body))


@router.delete("/places/{place_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_place(place_id: UUID, user: CurrentUser, session: SessionDep) -> Response:
    """Sources, classes and busy blocks at this place keep existing without a place."""
    await schedule.delete_place(session, user, place_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/sources/template", status_code=status.HTTP_201_CREATED)
async def create_template_source(
    body: TemplateSourceCreate,
    user: CurrentUser,
    session: SessionDep,
    student_id: StudentQuery = None,
) -> SourceOut:
    """A weekly class timetable with odd/even weeks, a term and breaks."""
    source, calendar = await schedule.create_template_source(session, user, student_id, body)
    return _source_out(source, calendar, user)


@router.post("/sources/ics", status_code=status.HTTP_201_CREATED)
async def create_ics_source(
    body: IcsSourceCreate,
    user: CurrentUser,
    session: SessionDep,
    student_id: StudentQuery = None,
) -> SourceOut:
    """Import an iCalendar feed: a link is downloaded now and re-read in the background,
    a file's content is imported once. A link that does not work is rejected (ics_* codes)."""
    source, calendar = await schedule.create_ics_source(session, user, student_id, body)
    return _source_out(source, calendar, user)


@router.put("/sources/{source_id}/template")
async def replace_template(
    source_id: UUID, body: TemplateIn, user: CurrentUser, session: SessionDep
) -> SourceOut:
    """Replace the term, breaks and classes. Send a class's id to keep it."""
    source, calendar = await schedule.replace_template(session, user, source_id, body)
    return _source_out(source, calendar, user)


@router.patch("/sources/{source_id}")
async def update_source(
    source_id: UUID, body: SourceUpdate, user: CurrentUser, session: SessionDep
) -> SourceOut:
    source, calendar = await schedule.update_source(session, user, source_id, body)
    return _source_out(source, calendar, user)


@router.delete("/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(source_id: UUID, user: CurrentUser, session: SessionDep) -> Response:
    """Removes the source with all its busy blocks."""
    await schedule.delete_source(session, user, source_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/sources/{source_id}/sync")
async def sync_source(source_id: UUID, user: CurrentUser, session: SessionDep) -> SourceOut:
    """Re-read the source now; `last_sync_changes` tells what changed."""
    source, calendar = await schedule.sync_now(session, user, source_id)
    return _source_out(source, calendar, user)


@router.put("/rules")
async def replace_rules(
    body: RulesIn, user: CurrentUser, session: SessionDep, student_id: StudentQuery = None
) -> list[RuleIn]:
    """Replace the calendar's scheduling rules. Send a rule's id to keep it."""
    rows = await availability.replace_rules(session, user, student_id, body)
    return [rule_of(row) for row in rows]


@router.post("/availability")
async def get_availability(
    body: AvailabilityRequest,
    user: CurrentUser,
    session: SessionDep,
    student_id: StudentQuery = None,
) -> AvailabilityOut:
    """Free time and slots of the calendar, with the reason for every closed stretch.

    Send `rules` to preview unsaved rules; send `tutoring_id` (your own calendar only)
    to see the time that suits both you and the student."""
    return await availability.calendar_availability(session, user, student_id, body)
