"""Free time and slots: what the engine found and why the rest is closed."""

from datetime import datetime, timedelta
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domain.intervals import Interval
from app.domain.rules import LessonFormat, Reason, Side, Zone, ZoneKind
from app.domain.slots import Availability, Slot, Verdict
from app.schemas.common import DurationMinutes
from app.schemas.rules import RuleIn

MAX_RANGE_DAYS = 31


def check_range(start: datetime, end: datetime) -> None:
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("start and end need a time zone, e.g. 2026-09-01T00:00:00Z")
    if end <= start:
        raise ValueError("end must be after start")
    if end - start > timedelta(days=MAX_RANGE_DAYS):
        raise ValueError(f"The range is at most {MAX_RANGE_DAYS} days")


class _Range(BaseModel):
    start: datetime
    end: datetime = Field(description=f"Exclusive, at most {MAX_RANGE_DAYS} days after start")
    step_minutes: Literal[15, 30, 60] = Field(default=30, description="Grid of slot starts")
    explain_at: datetime | None = Field(
        default=None, description="Also explain a lesson starting at this moment"
    )

    @field_validator("step_minutes", mode="before")
    @classmethod
    def _step_from_query(cls, value: object) -> object:
        # In a query string the step arrives as text, "30": a Literal does not convert it.
        return int(value) if isinstance(value, str) and value.isdigit() else value

    @model_validator(mode="after")
    def check(self) -> Self:
        check_range(self.start, self.end)
        if self.explain_at is not None:
            if self.explain_at.tzinfo is None:
                raise ValueError("explain_at needs a time zone")
            if not self.start <= self.explain_at < self.end:
                raise ValueError("explain_at must be inside the range")
        return self

    @property
    def window(self) -> Interval:
        return Interval(self.start, self.end)


class SlotSearch(_Range):
    duration_minutes: DurationMinutes = 60
    format: LessonFormat = LessonFormat.ONLINE

    @property
    def duration(self) -> timedelta:
        return timedelta(minutes=self.duration_minutes)


class TutoringSlotParams(_Range):
    """Without a duration or format, the ones agreed for the tutoring are used."""

    duration_minutes: DurationMinutes | None = None
    format: LessonFormat | None = None

    def with_defaults(self, duration_minutes: int, lesson_format: LessonFormat) -> SlotSearch:
        return SlotSearch(
            start=self.start,
            end=self.end,
            step_minutes=self.step_minutes,
            explain_at=self.explain_at,
            duration_minutes=self.duration_minutes or duration_minutes,
            format=self.format or lesson_format,
        )


class AvailabilityRequest(SlotSearch):
    """Free time of one calendar; the rules editor sends its unsaved rules to preview them."""

    rules: list[RuleIn] | None = Field(
        default=None, max_length=20, description="Unsaved rules to use instead of the saved ones"
    )
    tutoring_id: UUID | None = Field(
        default=None,
        description="Your own calendar only: also take the student of this tutoring into account",
    )


class ReasonOut(BaseModel):
    kind: ZoneKind
    side: Side | None = Field(description="own: the calendar asked about; partner: the student")
    hard: bool
    weight: int
    rule_index: int | None = Field(
        description="Position of the rule in its calendar's list (or in the unsaved rules sent)"
    )
    title: str | None

    @classmethod
    def of(cls, reason: Reason) -> Self:
        return cls(
            kind=reason.kind,
            side=reason.side,
            hard=reason.hard,
            weight=reason.weight,
            rule_index=int(reason.rule_id) if reason.rule_id is not None else None,
            title=reason.title,
        )


class IntervalOut(BaseModel):
    start: datetime
    end: datetime

    @classmethod
    def of(cls, interval: Interval) -> Self:
        return cls(start=interval.start, end=interval.end)


class ZoneOut(IntervalOut):
    reason: ReasonOut


class SlotOut(IntervalOut):
    penalty: int = Field(description="Total weight of the soft rules the slot breaks; 0 is best")
    reasons: list[ReasonOut]

    @classmethod
    def of_slot(cls, slot: Slot) -> Self:
        return cls(
            start=slot.interval.start,
            end=slot.interval.end,
            penalty=slot.penalty,
            reasons=[ReasonOut.of(reason) for reason in slot.reasons],
        )


class VerdictOut(IntervalOut):
    available: bool
    penalty: int
    reasons: list[ReasonOut] = Field(description="Why it is closed first, then the soft rules")

    @classmethod
    def of_verdict(cls, verdict: Verdict) -> Self:
        return cls(
            start=verdict.interval.start,
            end=verdict.interval.end,
            available=verdict.available,
            penalty=verdict.penalty,
            reasons=[ReasonOut.of(reason) for reason in verdict.reasons],
        )


def _zone(zone: Zone) -> ZoneOut:
    return ZoneOut(
        start=zone.interval.start, end=zone.interval.end, reason=ReasonOut.of(zone.reason)
    )


class AvailabilityOut(BaseModel):
    timezone: str = Field(description="Slot starts are on this zone's wall-clock grid")
    duration_minutes: int
    format: LessonFormat
    free: list[IntervalOut] = Field(description="Open time long enough for the lesson")
    slots: list[SlotOut]
    zones: list[ZoneOut] = Field(description="Closed or spoiled time, each with its reason")
    truncated: bool
    explanation: VerdictOut | None

    @classmethod
    def of(
        cls,
        availability: Availability,
        search: SlotSearch,
        timezone: str,
        verdict: Verdict | None,
    ) -> Self:
        return cls(
            timezone=timezone,
            duration_minutes=search.duration_minutes,
            format=search.format,
            free=[IntervalOut.of(interval) for interval in availability.free],
            slots=[SlotOut.of_slot(slot) for slot in availability.slots],
            zones=[_zone(zone) for zone in availability.zones],
            truncated=availability.truncated,
            explanation=VerdictOut.of_verdict(verdict) if verdict else None,
        )
