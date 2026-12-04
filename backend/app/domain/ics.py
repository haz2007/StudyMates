"""Busy time from an iCalendar (ICS) feed: university portals, Google and Apple calendars.

`recurring_ical_events` expands RRULE/RDATE/EXDATE and applies RECURRENCE-ID overrides;
this module decides what counts as busy time and turns every occurrence into a UTC
`BusyInterval` with a key that stays the same across syncs:

- all-day events (holidays, birthdays, "week 5" markers) are not busy time;
- cancelled events and events marked as free (TRANSP:TRANSPARENT) are not busy time;
- floating times (no time zone) are read in the time zone of the source;
- the key of a single event is its UID, of a series occurrence UID + its original start
  (RECURRENCE-ID), so a moved event updates the stored block instead of replacing it;
- the same occurrence listed twice (duplicate UIDs) is kept once;
- at most `MAX_OCCURRENCES` occurrences are taken, so a FREQ=MINUTELY rule cannot
  exhaust memory.
"""

import hashlib
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import recurring_ical_events
from icalendar import Calendar, Component

from app.domain.schedule import BusyInterval

MAX_OCCURRENCES = 5000
TITLE_MAX_LENGTH = 200
LOCATION_MAX_LENGTH = 300

# Floating times can be up to ±14 hours away from UTC: query a wider window and cut later.
_FLOATING_MARGIN = timedelta(days=1)
# A location that is a link or says so: a video call rather than a room.
_ONLINE_LOCATION = re.compile(
    r"https?://|\bwww\.|онлайн|online|дистанц|удал[её]нн|zoom|teams|webinar|вебинар|видеоконф",
    re.IGNORECASE,
)


class IcsError(ValueError):
    """The content is not a usable iCalendar file."""


@dataclass(frozen=True)
class IcsExpansion:
    intervals: list[BusyInterval]
    skipped: int
    """Occurrences in the window that are not busy time (all-day, cancelled, free, empty)."""
    truncated: bool
    """True when the window had more than MAX_OCCURRENCES occurrences."""


def parse_calendar(content: str | bytes) -> Calendar:
    try:
        calendar = Calendar.from_ical(content)
    except Exception as error:  # icalendar raises ValueError, KeyError, IndexError, ...
        raise IcsError("The file is not a valid iCalendar file") from error
    if not isinstance(calendar, Calendar) or calendar.name != "VCALENDAR":
        raise IcsError("The file is not a valid iCalendar file")
    return calendar


def calendar_name(calendar: Calendar) -> str | None:
    name = _text(calendar.get("X-WR-CALNAME"), TITLE_MAX_LENGTH)
    return name or None


def _text(value: Any, limit: int) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split())[:limit]


def _aware(value: datetime, zone: ZoneInfo) -> datetime:
    return value.replace(tzinfo=zone) if value.tzinfo is None else value


def _day_start(day: date, zone: ZoneInfo) -> datetime:
    if isinstance(day, datetime):
        return _aware(day, zone)
    return datetime(day.year, day.month, day.day, tzinfo=zone)


def _moment(component: Component, name: str) -> date | datetime | None:
    prop = component.get(name)
    if prop is None:
        return None
    moment = prop.dt
    return moment if isinstance(moment, date) else None


def _uid(component: Component) -> str:
    uid = _text(component.get("UID"), 255)
    if uid:
        return uid
    # Not allowed by RFC 5545, but exported files sometimes lack it.
    summary = _text(component.get("SUMMARY"), TITLE_MAX_LENGTH)
    return "no-uid-" + hashlib.sha256(summary.encode()).hexdigest()[:16]


def _recurring_uids(calendar: Calendar) -> set[str]:
    """UIDs of series: a rule, extra dates or overridden occurrences."""
    return {
        _uid(event)
        for event in calendar.walk("VEVENT")
        if any(name in event for name in ("RRULE", "RDATE", "RECURRENCE-ID"))
    }


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _occurrence_key(component: Component, uid: str, start: datetime, zone: ZoneInfo) -> str:
    """An occurrence of a series: UID + its original start (RECURRENCE-ID)."""
    original = _moment(component, "RECURRENCE-ID")
    if isinstance(original, datetime):
        start = _aware(original, zone)
    return f"{uid}@{_stamp(start)}"


def _is_busy(component: Component) -> bool:
    status = str(component.get("STATUS", "")).upper()
    transparency = str(component.get("TRANSP", "")).upper()
    return status != "CANCELLED" and transparency != "TRANSPARENT"


def _occurrences(calendar: Calendar, query_start: datetime) -> Iterator[Component]:
    try:
        query = recurring_ical_events.of(calendar, skip_bad_series=True)
        yield from query.after(query_start)
    except recurring_ical_events.InvalidCalendar as error:
        raise IcsError("The calendar has an invalid recurrence rule") from error


def expand_ics(
    calendar: Calendar,
    window_start: datetime,
    window_end: datetime,
    timezone: str,
    limit: int = MAX_OCCURRENCES,
) -> IcsExpansion:
    """Busy occurrences that overlap [window_start, window_end), by start time.

    `timezone` is the source's time zone, used for floating times. Times with a TZID,
    in UTC, or covered by X-WR-TIMEZONE keep their own zone.
    """
    zone = ZoneInfo(timezone)
    recurring = _recurring_uids(calendar)
    stop_after = window_end + _FLOATING_MARGIN
    intervals: dict[str, BusyInterval] = {}
    skipped = 0
    seen = 0
    truncated = False

    for component in _occurrences(calendar, window_start - _FLOATING_MARGIN):
        start = _moment(component, "DTSTART")
        end = _moment(component, "DTEND")
        if start is None:
            continue
        if isinstance(start, datetime) and _aware(start, zone) >= stop_after:
            break
        seen += 1
        if seen > limit:
            truncated = True
            break
        if not isinstance(start, datetime) or not isinstance(end, datetime):
            # All-day: a holiday or a "week 5" marker, not a busy period.
            if _day_start(start, zone) < window_end and _day_start(end or start, zone) > (
                window_start
            ):
                skipped += 1
            continue
        starts_at = _aware(start, zone).astimezone(UTC)
        ends_at = _aware(end, zone).astimezone(UTC)
        if not starts_at < window_end or not ends_at > window_start:
            continue
        if not _is_busy(component) or ends_at <= starts_at:
            skipped += 1
            continue
        uid = _uid(component)
        # A single event is its UID: moving it updates the block, not replaces it.
        key = _occurrence_key(component, uid, starts_at, zone) if uid in recurring else uid
        if key in intervals:
            continue
        location = _text(component.get("LOCATION"), LOCATION_MAX_LENGTH) or None
        intervals[key] = BusyInterval(
            key=key,
            starts_at=starts_at,
            ends_at=ends_at,
            title=_text(component.get("SUMMARY"), TITLE_MAX_LENGTH),
            location=location,
            online=looks_online(location),
        )

    ordered = sorted(intervals.values(), key=lambda item: (item.starts_at, item.key))
    return IcsExpansion(intervals=ordered, skipped=skipped, truncated=truncated)


def looks_online(location: str | None) -> bool:
    """Whether an event's location reads as online: a meeting link, «онлайн», Zoom."""
    return location is not None and _ONLINE_LOCATION.search(location) is not None
