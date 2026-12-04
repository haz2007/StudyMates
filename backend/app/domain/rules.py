"""Scheduling rules: which time is closed for lessons, and why.

Every rule of a person turns into zones, intervals with a reason. Zones of a hard rule are
closed for lessons; zones of a soft rule stay open but cost a slot the rule's weight. The
person's busy blocks (classes, imported calendars) and booked lessons are hard zones too,
so any reason a time is closed is a zone, and explaining a slot means listing the zones it
touches (app/domain/slots.py).

Rules belong to a calendar, like its sources and places: a tutor sets working hours and a
daily limit, a student sets how long it takes to get home or to a lesson from each of
their places, for in-person or online classes. Wall-clock rules are read in the owner's
time zone, so a student abroad keeps their evenings across a daylight saving change.
"""

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from typing import ClassVar
from uuid import UUID
from zoneinfo import ZoneInfo

from app.domain.intervals import Interval, IntervalSet
from app.domain.schedule import BusyInterval

MIDNIGHT = time(0)


class LessonFormat(StrEnum):
    ONLINE = "online"
    OFFLINE = "offline"


class RuleKind(StrEnum):
    WORKING_HOURS = "working_hours"
    DAYS_OFF = "days_off"
    BUFFER = "buffer"
    TRAVEL = "travel"
    ONLINE_ONLY = "online_only"
    DAILY_LIMIT = "daily_limit"
    MIN_BREAK = "min_break"


class ZoneKind(StrEnum):
    """Why time is closed: a rule, or something that is not a rule."""

    BUSY = "busy"
    LESSON = "lesson"
    PAST = "past"
    WORKING_HOURS = "working_hours"
    DAYS_OFF = "days_off"
    BUFFER = "buffer"
    TRAVEL = "travel"
    ONLINE_ONLY = "online_only"
    DAILY_LIMIT = "daily_limit"
    MIN_BREAK = "min_break"


class ClassFilter(StrEnum):
    """Which busy blocks a rule applies to, by how the class is held."""

    ANY = "any"
    OFFLINE = "offline"
    ONLINE = "online"

    def matches(self, block: BusyInterval) -> bool:
        return self is ClassFilter.ANY or (self is ClassFilter.ONLINE) == block.online


class Side(StrEnum):
    """Whose zone it is: the calendar that was asked about, or the other side of a tutoring."""

    OWN = "own"
    PARTNER = "partner"


# Rule parameters.


@dataclass(frozen=True)
class DayWindow:
    """Open hours on one weekday. An `end` of 00:00 means midnight at the end of the day."""

    weekday: int
    start: time
    end: time

    def __post_init__(self) -> None:
        if not 0 <= self.weekday <= 6:
            raise ValueError("weekday must be between 0 (Monday) and 6 (Sunday)")
        if self.end != MIDNIGHT and self.end <= self.start:
            raise ValueError("A window must end after it starts")


@dataclass(frozen=True)
class DateSpan:
    """Days off from `start` to `end`, both included: a vacation, a holiday."""

    start: date
    end: date
    title: str = ""

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError("A date span cannot end before it starts")

    def __contains__(self, day: object) -> bool:
        return isinstance(day, date) and self.start <= day <= self.end


@dataclass(frozen=True)
class PlaceMinutes:
    place_id: UUID
    minutes: int


@dataclass(frozen=True)
class WorkingHours:
    """Lessons only inside these windows; a weekday without windows is closed."""

    kind: ClassVar[RuleKind] = RuleKind.WORKING_HOURS
    windows: tuple[DayWindow, ...]


@dataclass(frozen=True)
class DaysOff:
    kind: ClassVar[RuleKind] = RuleKind.DAYS_OFF
    weekdays: frozenset[int] = frozenset()
    dates: tuple[DateSpan, ...] = ()


@dataclass(frozen=True)
class PerPlace:
    """Minutes that depend on where a busy block is: the default, or a place's own.

    `classes` narrows the rule to online or in-person busy blocks.
    """

    minutes: int
    places: tuple[PlaceMinutes, ...] = ()
    classes: ClassFilter = ClassFilter.ANY

    def minutes_at(self, place_id: UUID | None) -> int:
        for item in self.places:
            if item.place_id == place_id:
                return item.minutes
        return self.minutes


@dataclass(frozen=True)
class Buffer(PerPlace):
    """Time after a busy block before a lesson can start: getting home, a rest."""

    kind: ClassVar[RuleKind] = RuleKind.BUFFER


@dataclass(frozen=True)
class Travel(PerPlace):
    """Time to get to a busy block and away from it, before and after.

    Nobody travels between an online class and an online lesson: then it does not apply.
    """

    kind: ClassVar[RuleKind] = RuleKind.TRAVEL


@dataclass(frozen=True)
class OnlineOnly:
    """On these weekdays lessons are online only: offline ones are closed."""

    kind: ClassVar[RuleKind] = RuleKind.ONLINE_ONLY
    weekdays: frozenset[int]


@dataclass(frozen=True)
class DailyLimit:
    """At most this many lessons a day: a full day is closed."""

    kind: ClassVar[RuleKind] = RuleKind.DAILY_LIMIT
    max_lessons: int


@dataclass(frozen=True)
class MinBreak:
    """At least this many minutes between two lessons."""

    kind: ClassVar[RuleKind] = RuleKind.MIN_BREAK
    minutes: int


RuleParams = WorkingHours | DaysOff | Buffer | Travel | OnlineOnly | DailyLimit | MinBreak


@dataclass(frozen=True)
class Rule:
    id: str
    params: RuleParams
    hard: bool = True
    weight: int = 1
    """What breaking a soft rule costs a slot; hard rules close time instead."""

    @property
    def kind(self) -> RuleKind:
        return self.params.kind


@dataclass(frozen=True)
class Person:
    """One side of a lesson with everything that closes their time."""

    side: Side
    timezone: str
    busy: tuple[BusyInterval, ...] = ()
    lessons: tuple[Interval, ...] = ()
    """Booked lessons (from stage 4 on)."""
    rules: tuple[Rule, ...] = ()


# Zones.


@dataclass(frozen=True)
class Reason:
    kind: ZoneKind
    side: Side | None
    hard: bool
    weight: int = 0
    rule_id: str | None = None
    title: str | None = None
    """What exactly: the class of a busy block, the name of a vacation."""

    @property
    def rule_key(self) -> tuple[Side | None, str | None, ZoneKind]:
        """One rule breaks a slot once, however many of its zones the slot touches."""
        return self.side, self.rule_id, self.kind


@dataclass(frozen=True)
class Zone:
    interval: Interval
    reason: Reason


@dataclass(frozen=True)
class _Days:
    """Local days of a person around a window."""

    zone: ZoneInfo
    days: list[date] = field(default_factory=list)

    @classmethod
    def around(cls, window: Interval, zone: ZoneInfo) -> "_Days":
        # One extra day on each side: the local date and the UTC date differ by up to a day.
        first = window.start.astimezone(zone).date() - timedelta(days=1)
        last = window.end.astimezone(zone).date() + timedelta(days=1)
        return cls(zone, [first + timedelta(days=n) for n in range((last - first).days + 1)])

    def start_of(self, day: date) -> datetime:
        return local_moment(day, MIDNIGHT, self.zone)

    def whole(self, day: date) -> Interval:
        return Interval(self.start_of(day), self.start_of(day + timedelta(days=1)))

    @property
    def span(self) -> Interval:
        return Interval(self.start_of(self.days[0]), self.start_of(self.days[-1] + timedelta(1)))


def local_moment(day: date, wall_time: time, zone: ZoneInfo) -> datetime:
    """Wall-clock time → UTC. A time skipped by a spring-forward change is read with the
    offset before the change, so the day still starts at its first real moment."""
    return datetime.combine(day, wall_time, tzinfo=zone).astimezone(UTC)


def _window_interval(day: date, window: DayWindow, days: _Days) -> Interval | None:
    start = local_moment(day, window.start, days.zone)
    if window.end == MIDNIGHT:
        end = days.start_of(day + timedelta(days=1))
    else:
        end = local_moment(day, window.end, days.zone)
    # A window inside the hour skipped by a spring-forward change has no real time.
    return Interval(start, end) if end > start else None


def _rule_intervals(
    params: RuleParams, person: Person, days: _Days, lesson_format: LessonFormat
) -> Iterator[tuple[Interval, str | None]]:
    """Closed time of one rule, with a title where there is one."""
    match params:
        case WorkingHours(windows=windows):
            open_time = IntervalSet(
                interval
                for day in days.days
                for window in windows
                if window.weekday == day.weekday()
                and (interval := _window_interval(day, window, days)) is not None
            )
            for interval in open_time.complement(days.span):
                yield interval, None
        case DaysOff(weekdays=weekdays, dates=dates):
            for day in days.days:
                if day.weekday() in weekdays:
                    yield days.whole(day), None
                    continue
                span = next((span for span in dates if day in span), None)
                if span is not None:
                    yield days.whole(day), span.title or None
        case OnlineOnly(weekdays=weekdays):
            if lesson_format is LessonFormat.OFFLINE:
                for day in days.days:
                    if day.weekday() in weekdays:
                        yield days.whole(day), None
        case Buffer():
            for block in person.busy:
                minutes = params.minutes_at(block.place_id)
                if minutes > 0 and params.classes.matches(block):
                    after = Interval(block.ends_at, block.ends_at + timedelta(minutes=minutes))
                    yield after, block.title or None
        case Travel():
            for block in person.busy:
                travel = timedelta(minutes=params.minutes_at(block.place_id))
                both_online = block.online and lesson_format is LessonFormat.ONLINE
                if travel and params.classes.matches(block) and not both_online:
                    yield Interval(block.starts_at - travel, block.starts_at), block.title or None
                    yield Interval(block.ends_at, block.ends_at + travel), block.title or None
        case DailyLimit(max_lessons=max_lessons):
            per_day = Counter(
                lesson.start.astimezone(days.zone).date() for lesson in person.lessons
            )
            for day in days.days:
                if per_day[day] >= max_lessons:
                    yield days.whole(day), None
        case MinBreak(minutes=minutes):
            pause = timedelta(minutes=minutes)
            for lesson in person.lessons:
                yield Interval(lesson.start - pause, lesson.start), None
                yield Interval(lesson.end, lesson.end + pause), None


def person_zones(person: Person, window: Interval, lesson_format: LessonFormat) -> list[Zone]:
    """Everything that closes or spoils the person's time inside the window."""
    zones = [
        Zone(
            Interval(block.starts_at, block.ends_at),
            Reason(ZoneKind.BUSY, person.side, True, title=block.title),
        )
        for block in person.busy
    ]
    zones += [Zone(lesson, Reason(ZoneKind.LESSON, person.side, True)) for lesson in person.lessons]
    days = _Days.around(window, ZoneInfo(person.timezone))
    for rule in person.rules:
        for interval, title in _rule_intervals(rule.params, person, days, lesson_format):
            reason = Reason(
                ZoneKind(rule.kind.value),
                person.side,
                rule.hard,
                weight=0 if rule.hard else rule.weight,
                rule_id=rule.id,
                title=title,
            )
            zones.append(Zone(interval, reason))
    return clip_zones(zones, window)


def clip_zones(zones: Iterable[Zone], window: Interval) -> list[Zone]:
    clipped = []
    for zone in zones:
        start = max(zone.interval.start, window.start)
        end = min(zone.interval.end, window.end)
        if start < end:
            clipped.append(Zone(Interval(start, end), zone.reason))
    clipped.sort(key=lambda zone: (zone.interval, zone.reason.kind))
    return clipped
