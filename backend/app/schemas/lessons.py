from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

from app.domain.permissions import Action
from app.models import LessonFormat, LessonStatus
from app.services.lessons import LessonView, SeriesResult


class LessonBookIn(BaseModel):
    tutoring_id: UUID
    starts_at: AwareDatetime = Field(
        description="The lesson lasts as long as agreed for the tutoring"
    )


class LessonRescheduleIn(BaseModel):
    starts_at: AwareDatetime


class SeriesBookIn(BaseModel):
    tutoring_id: UUID
    starts_at: AwareDatetime = Field(description="The first lesson; then every week")
    weeks: int = Field(ge=2, le=26)


class LessonCancelIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


class LessonOut(BaseModel):
    id: UUID
    tutoring_id: UUID
    series_id: UUID | None = Field(description="Set for a lesson of a weekly series")
    tutor_id: UUID
    tutor_name: str
    student_id: UUID
    student_name: str
    subject: str
    starts_at: datetime
    ends_at: datetime
    format: LessonFormat
    status: LessonStatus
    price_kopecks: int
    late_cancellation: bool = Field(
        description="Cancelled by the student's side later than the tutor allows"
    )
    cancel_reason: str | None
    conflict: bool = Field(
        description="Busy time of either side now overlaps this lesson ahead: move it"
    )
    allowed_actions: list[Action] = Field(
        description="lesson.book: reschedule or cancel; lesson.confirm: confirm a request"
    )

    @classmethod
    def of(cls, view: LessonView) -> Self:
        lesson = view.lesson
        return cls(
            id=lesson.id,
            tutoring_id=lesson.tutoring_id,
            series_id=lesson.series_id,
            tutor_id=lesson.tutor_id,
            tutor_name=view.tutor_name,
            student_id=lesson.student_id,
            student_name=view.student_name,
            subject=view.subject,
            starts_at=lesson.starts_at,
            ends_at=lesson.ends_at,
            format=lesson.lesson_format,
            status=lesson.status,
            price_kopecks=lesson.price_kopecks,
            late_cancellation=lesson.late_cancellation,
            cancel_reason=lesson.cancel_reason,
            conflict=view.conflict,
            allowed_actions=view.actions,
        )


class SkippedWeekOut(BaseModel):
    starts_at: datetime
    code: str = Field(description="slot_unavailable or slot_taken")


class SeriesOut(BaseModel):
    series_id: UUID
    booked: list[LessonOut]
    skipped: list[SkippedWeekOut] = Field(description="Weeks not free for both, left out")

    @classmethod
    def of(cls, result: SeriesResult) -> Self:
        return cls(
            series_id=result.series_id,
            booked=[LessonOut.of(view) for view in result.booked],
            skipped=[SkippedWeekOut(starts_at=start, code=code) for start, code in result.skipped],
        )
