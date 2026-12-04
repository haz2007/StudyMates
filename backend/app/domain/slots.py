"""Free slots for a lesson: the time both sides have open, scored by soft rules.

Open time is the window minus every hard zone of every person. A slot is a lesson of the
requested length that starts on the grid (every 15, 30 or 60 minutes of the asking side's
wall clock) and fits entirely into open time. Its penalty is the total weight of the soft
rules it breaks, each rule counted once. `explain` answers for any start time whether a
lesson fits there and which zones stand in the way.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from app.domain.intervals import Interval, IntervalSet
from app.domain.rules import LessonFormat, Person, Reason, Zone, ZoneKind, clip_zones, person_zones

DEFAULT_STEP = timedelta(minutes=30)
DEFAULT_LIMIT = 500


@dataclass(frozen=True)
class SlotQuery:
    window: Interval
    duration: timedelta
    lesson_format: LessonFormat
    timezone: str
    """Slot starts are on the grid of this zone's wall clock."""
    step: timedelta = DEFAULT_STEP
    now: datetime | None = None
    """Time before this is closed as past."""
    limit: int = DEFAULT_LIMIT

    def __post_init__(self) -> None:
        if self.duration <= timedelta(0):
            raise ValueError("A lesson must last some time")
        if self.step <= timedelta(0) or timedelta(hours=1) % self.step:
            raise ValueError("The step must divide an hour: 15, 30 or 60 minutes")


@dataclass(frozen=True)
class Slot:
    interval: Interval
    penalty: int
    reasons: tuple[Reason, ...]
    """Soft rules the slot breaks."""


@dataclass(frozen=True)
class Verdict:
    interval: Interval
    available: bool
    penalty: int
    reasons: tuple[Reason, ...]
    """Hard reasons first (why it is closed), then the soft rules it breaks."""


@dataclass(frozen=True)
class Availability:
    zones: tuple[Zone, ...]
    free: IntervalSet
    """Open time, only the stretches long enough for the lesson."""
    slots: tuple[Slot, ...]
    truncated: bool
    """More slots fit than `limit`: the latest ones are left out."""


def _past_zone(window: Interval, now: datetime | None) -> list[Zone]:
    if now is None or now <= window.start:
        return []
    return [Zone(Interval(window.start, min(now, window.end)), Reason(ZoneKind.PAST, None, True))]


def collect_zones(
    people: tuple[Person, ...] | list[Person],
    window: Interval,
    lesson_format: LessonFormat,
    now: datetime | None = None,
) -> list[Zone]:
    zones = _past_zone(window, now)
    for person in people:
        zones += person_zones(person, window, lesson_format)
    return clip_zones(zones, window)


def align_up(moment: datetime, step: timedelta, timezone: ZoneInfo) -> datetime:
    """The first moment at or after `moment` that is on the grid of the local wall clock."""
    offset = moment.astimezone(timezone).utcoffset() or timedelta(0)
    local = moment + offset
    epoch = datetime(2000, 1, 3, tzinfo=UTC)  # a Monday at midnight
    remainder = (local - epoch) % step
    return moment if not remainder else moment + (step - remainder)


def _soft_rules(zones: list[Zone]) -> dict[tuple[object, ...], tuple[Reason, IntervalSet]]:
    grouped: dict[tuple[object, ...], tuple[Reason, list[Interval]]] = {}
    for zone in zones:
        if zone.reason.hard:
            continue
        grouped.setdefault(zone.reason.rule_key, (zone.reason, []))[1].append(zone.interval)
    return {key: (reason, IntervalSet(intervals)) for key, (reason, intervals) in grouped.items()}


def find_slots(query: SlotQuery, people: tuple[Person, ...] | list[Person]) -> Availability:
    zones = collect_zones(people, query.window, query.lesson_format, query.now)
    closed = IntervalSet(zone.interval for zone in zones if zone.reason.hard)
    open_time = closed.complement(query.window)
    free = IntervalSet(interval for interval in open_time if interval.duration >= query.duration)
    soft = _soft_rules(zones)
    timezone = ZoneInfo(query.timezone)

    slots: list[Slot] = []
    truncated = False
    for stretch in free:
        start = align_up(stretch.start, query.step, timezone)
        while start + query.duration <= stretch.end:
            if len(slots) == query.limit:
                truncated = True
                break
            interval = Interval(start, start + query.duration)
            broken = tuple(
                reason for reason, spoiled in soft.values() if spoiled.overlaps(interval)
            )
            slots.append(Slot(interval, sum(reason.weight for reason in broken), broken))
            start += query.step
        if truncated:
            break
    return Availability(tuple(zones), free, tuple(slots), truncated)


def explain(
    start: datetime,
    duration: timedelta,
    lesson_format: LessonFormat,
    people: tuple[Person, ...] | list[Person],
    now: datetime | None = None,
) -> Verdict:
    """Whether a lesson fits at `start`, and every reason it does not or is worse."""
    interval = Interval(start, start + duration)
    zones = collect_zones(people, interval, lesson_format, now)
    hard: dict[Reason, None] = {}
    soft: dict[tuple[object, ...], Reason] = {}
    for zone in zones:
        if zone.reason.hard:
            hard.setdefault(zone.reason)
        else:
            soft.setdefault(zone.reason.rule_key, zone.reason)
    penalty = sum(reason.weight for reason in soft.values())
    reasons = (*hard, *sorted(soft.values(), key=lambda reason: -reason.weight))
    return Verdict(interval, not hard, penalty, reasons)
