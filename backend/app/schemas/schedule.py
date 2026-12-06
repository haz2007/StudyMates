from datetime import date, datetime, time, timedelta
from typing import Annotated, Any, Self
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.domain.permissions import Action
from app.domain.schedule import WeekParity
from app.integrations.ics_fetch import MAX_ICS_BYTES
from app.models import BusyBlock, Place, ScheduleSource, SourceKind
from app.schemas.common import TimeZoneName
from app.schemas.rules import RuleIn

MAX_TERM_DAYS = 366
MAX_ENTRIES = 100
MAX_BREAKS = 30
MAX_BUSY_RANGE_DAYS = 100

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
BreakTitle = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
FeedUrl = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class PlaceIn(BaseModel):
    name: Name
    address: Address | None = None


class PlaceUpdate(BaseModel):
    name: Name | None = None
    address: Address | None = None


class PlaceOut(BaseModel):
    id: UUID
    name: str
    address: str | None

    @classmethod
    def of(cls, place: Place) -> Self:
        return cls(id=place.id, name=place.name, address=place.address)


class TemplateEntryIn(BaseModel):
    id: UUID | None = None
    """An existing entry keeps its id, so its classes are updated rather than replaced."""
    weekday: int = Field(ge=0, le=6, description="0 is Monday")
    starts_at: time
    ends_at: time
    weeks: WeekParity = WeekParity.EVERY
    title: Title
    place_id: UUID | None = None
    online: bool = False
    """Held online: travel and buffers for in-person classes skip it."""

    @model_validator(mode="after")
    def check_times(self) -> Self:
        if self.ends_at <= self.starts_at:
            raise ValueError("A class must end after it starts")
        return self


class BreakIn(BaseModel):
    start_date: date
    end_date: date
    title: BreakTitle = ""

    @model_validator(mode="after")
    def check_dates(self) -> Self:
        if self.end_date < self.start_date:
            raise ValueError("A break cannot end before it starts")
        return self


class TemplateIn(BaseModel):
    term_start: date
    term_end: date
    parity_anchor: date | None = None
    """Any day of an odd week; the first week of the term when empty."""
    entries: list[TemplateEntryIn] = Field(default_factory=list, max_length=MAX_ENTRIES)
    breaks: list[BreakIn] = Field(default_factory=list, max_length=MAX_BREAKS)

    @model_validator(mode="after")
    def check_term(self) -> Self:
        if self.term_end < self.term_start:
            raise ValueError("The term cannot end before it starts")
        if (self.term_end - self.term_start).days > MAX_TERM_DAYS:
            raise ValueError("A term is at most a year long")
        ids = [entry.id for entry in self.entries if entry.id is not None]
        if len(ids) != len(set(ids)):
            raise ValueError("Entry ids must be unique")
        return self


class TemplateSourceCreate(TemplateIn):
    name: Name
    timezone: TimeZoneName | None = None
    default_place_id: UUID | None = None


class IcsSourceCreate(BaseModel):
    """A link to a feed (kept in sync) or the text of an .ics file (imported once)."""

    name: Name | None = None
    timezone: TimeZoneName | None = None
    default_place_id: UUID | None = None
    url: FeedUrl | None = None
    content: str | None = Field(default=None, max_length=MAX_ICS_BYTES)

    @model_validator(mode="after")
    def one_of_url_or_content(self) -> Self:
        if (self.url is None) == (self.content is None):
            raise ValueError("Send either a link or the file content")
        return self


class SourceUpdate(BaseModel):
    name: Name | None = None
    timezone: TimeZoneName | None = None
    default_place_id: UUID | None = None


class TemplateEntryOut(BaseModel):
    id: UUID
    weekday: int
    starts_at: time
    ends_at: time
    weeks: WeekParity
    title: str
    place_id: UUID | None
    online: bool


class BreakOut(BaseModel):
    id: UUID
    start_date: date
    end_date: date
    title: str


class SyncChanges(BaseModel):
    added: int
    updated: int
    removed: int
    skipped: int
    truncated: bool


class SourceOut(BaseModel):
    id: UUID
    kind: SourceKind
    name: str
    timezone: str
    default_place_id: UUID | None
    term_start: date | None
    term_end: date | None
    parity_anchor: date | None
    ics_url: str | None
    """Shown only to those who manage the calendar: private feed links carry a secret."""
    last_synced_at: datetime | None
    last_sync_error: str | None
    last_sync_changes: SyncChanges | None
    entries: list[TemplateEntryOut]
    breaks: list[BreakOut]

    @classmethod
    def of(cls, source: ScheduleSource, *, can_manage: bool) -> Self:
        """Expects `entries` and `breaks` to be loaded."""
        changes: dict[str, Any] | None = source.last_sync_changes
        return cls(
            id=source.id,
            kind=source.kind,
            name=source.name,
            timezone=source.timezone,
            default_place_id=source.default_place_id,
            term_start=source.term_start,
            term_end=source.term_end,
            parity_anchor=source.parity_anchor,
            ics_url=source.ics_url if can_manage else None,
            last_synced_at=source.last_synced_at,
            last_sync_error=source.last_sync_error,
            last_sync_changes=SyncChanges(**changes) if changes else None,
            entries=[
                TemplateEntryOut(
                    id=entry.id,
                    weekday=entry.weekday,
                    starts_at=entry.starts_at,
                    ends_at=entry.ends_at,
                    weeks=entry.weeks,
                    title=entry.title,
                    place_id=entry.place_id,
                    online=entry.online,
                )
                for entry in source.entries
            ],
            breaks=[
                BreakOut(
                    id=pause.id,
                    start_date=pause.start_date,
                    end_date=pause.end_date,
                    title=pause.title,
                )
                for pause in source.breaks
            ],
        )


class CalendarOut(BaseModel):
    """A person's busy-time setup: whose it is, what the viewer may do, sources and places."""

    user_id: UUID | None
    student_id: UUID | None
    timezone: str
    """The owner's time zone: the default for new sources and for showing the calendar."""
    allowed_actions: list[Action]
    sources: list[SourceOut]
    places: list[PlaceOut]
    rules: list[RuleIn] = Field(description="Scheduling rules, in the editor's order")
    subjects: list[str] = Field(
        description="Titles of the busy blocks, A to Z: one colour each in the calendar"
    )


class BusyBlockOut(BaseModel):
    id: UUID
    source_id: UUID
    starts_at: datetime
    ends_at: datetime
    title: str
    location: str | None
    place_id: UUID | None
    online: bool

    @classmethod
    def of(cls, block: BusyBlock) -> Self:
        return cls(
            id=block.id,
            source_id=block.source_id,
            starts_at=block.starts_at,
            ends_at=block.ends_at,
            title=block.title,
            location=block.location,
            place_id=block.place_id,
            online=block.online,
        )


MAX_MANUAL_BLOCK_DAYS = 92


class BusyBlockIn(BaseModel):
    """Busy time typed in by hand: a doctor's appointment, a trip, a holiday."""

    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    starts_at: datetime = Field(description="With a time zone")
    ends_at: datetime = Field(
        description=f"After starts_at, at most {MAX_MANUAL_BLOCK_DAYS} days later"
    )

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("starts_at and ends_at need a time zone")
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        if self.ends_at - self.starts_at > timedelta(days=MAX_MANUAL_BLOCK_DAYS):
            raise ValueError(f"A block is at most {MAX_MANUAL_BLOCK_DAYS} days long")
        return self


def check_busy_range(start: datetime, end: datetime) -> None:
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("start and end need a time zone, e.g. 2026-09-01T00:00:00Z")
    if end <= start:
        raise ValueError("end must be after start")
    if end - start > timedelta(days=MAX_BUSY_RANGE_DAYS):
        raise ValueError(f"The range is at most {MAX_BUSY_RANGE_DAYS} days")
