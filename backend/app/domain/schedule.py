"""Busy time from a weekly class schedule: odd and even weeks, terms and breaks.

A university timetable repeats every week or every other week ("odd"/"even" weeks) during
a term, with breaks (holidays, exam session) when there are no classes. Times in the
template are wall-clock times in the owner's time zone; expanding the template turns them
into concrete UTC intervals, so daylight saving time abroad is handled by zoneinfo.

Nothing here touches the database: the services store templates and the expanded
intervals, the rules below are covered by unit tests (tests/domain/test_schedule.py).
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from uuid import UUID
from zoneinfo import ZoneInfo


class WeekParity(StrEnum):
    EVERY = "every"
    ODD = "odd"
    EVEN = "even"


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def week_number(day: date, anchor: date) -> int:
    """Number of the week that contains `day`, counting the week of `anchor` as week 1.

    Weeks start on Monday. Before the anchor the numbers go 0, -1, ... so parity keeps
    alternating: a schedule set up mid-term still knows which weeks were odd.
    """
    return (monday_of(day) - monday_of(anchor)).days // 7 + 1


def week_parity(day: date, anchor: date) -> WeekParity:
    """Week 1 (the anchor's week) is odd, as at most Russian universities."""
    return WeekParity.ODD if week_number(day, anchor) % 2 == 1 else WeekParity.EVEN


def runs_in_week(weeks: WeekParity, day: date, anchor: date) -> bool:
    return weeks is WeekParity.EVERY or weeks is week_parity(day, anchor)


@dataclass(frozen=True)
class DateRange:
    """Both ends included: a holiday from 1 to 10 January covers ten days."""

    start: date
    end: date

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError("A date range cannot end before it starts")

    def __contains__(self, day: object) -> bool:
        return isinstance(day, date) and self.start <= day <= self.end


@dataclass(frozen=True)
class TemplateEntry:
    """One class in the weekly timetable."""

    key: str
    """Stable id of the entry: the expanded occurrences are keyed by it."""
    weekday: int
    """0 is Monday, as in `date.weekday()`."""
    start: time
    end: time
    weeks: WeekParity
    title: str
    place_id: UUID | None = None
    online: bool = False
    """Held online: no one needs to travel to it."""

    def __post_init__(self) -> None:
        if not 0 <= self.weekday <= 6:
            raise ValueError("weekday must be between 0 (Monday) and 6 (Sunday)")
        if self.end <= self.start:
            raise ValueError("A class must end after it starts on the same day")


@dataclass(frozen=True)
class WeeklyTemplate:
    timezone: str
    term: DateRange
    parity_anchor: date
    """Any day of week 1 (an odd week)."""
    entries: tuple[TemplateEntry, ...]
    breaks: tuple[DateRange, ...] = ()

    def has_classes_on(self, day: date) -> bool:
        return day in self.term and not any(day in pause for pause in self.breaks)


@dataclass(frozen=True)
class BusyInterval:
    """A concrete busy period. `key` identifies the occurrence across re-expansions."""

    key: str
    starts_at: datetime
    ends_at: datetime
    title: str
    place_id: UUID | None = None
    location: str | None = None
    online: bool = False
    """Held online, from the template or a link in the event's location."""

    def __post_init__(self) -> None:
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("Busy intervals use aware datetimes")
        if self.ends_at <= self.starts_at:
            raise ValueError("A busy interval must end after it starts")

    def overlaps(self, start: datetime, end: datetime) -> bool:
        return self.starts_at < end and self.ends_at > start


def to_utc(day: date, wall_time: time, zone: ZoneInfo) -> datetime:
    """Wall-clock time in a zone → UTC.

    A time that does not exist (skipped by a spring-forward change) is read with the
    offset before the change, so 02:30 becomes 03:30 local; a repeated autumn time takes
    its first occurrence. Classes rarely start at 2 a.m., but the result is defined.
    """
    return datetime.combine(day, wall_time, tzinfo=zone).astimezone(UTC)


def _days(first: date, last: date) -> Iterator[date]:
    day = first
    while day <= last:
        yield day
        day += timedelta(days=1)


def expand_template(
    template: WeeklyTemplate, window_start: datetime, window_end: datetime
) -> list[BusyInterval]:
    """Every class of the template that overlaps [window_start, window_end), by start time."""
    zone = ZoneInfo(template.timezone)
    # One extra day on each side: local dates and UTC dates differ by up to a day.
    first = max(template.term.start, window_start.astimezone(zone).date() - timedelta(days=1))
    last = min(template.term.end, window_end.astimezone(zone).date() + timedelta(days=1))

    intervals = []
    for day in _days(first, last):
        if not template.has_classes_on(day):
            continue
        for entry in template.entries:
            if entry.weekday != day.weekday():
                continue
            if not runs_in_week(entry.weeks, day, template.parity_anchor):
                continue
            interval = BusyInterval(
                key=f"{entry.key}@{day.isoformat()}",
                starts_at=to_utc(day, entry.start, zone),
                ends_at=to_utc(day, entry.end, zone),
                title=entry.title,
                place_id=entry.place_id,
                online=entry.online,
            )
            if interval.overlaps(window_start, window_end):
                intervals.append(interval)
    intervals.sort(key=lambda item: (item.starts_at, item.key))
    return intervals
