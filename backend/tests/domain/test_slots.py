"""Slots of a tutor with a student: open time of both, the grid, penalties, explanations."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.domain.intervals import Interval
from app.domain.rules import (
    Buffer,
    DaysOff,
    DayWindow,
    LessonFormat,
    MinBreak,
    Person,
    Rule,
    Side,
    WorkingHours,
    ZoneKind,
)
from app.domain.schedule import BusyInterval
from app.domain.slots import SlotQuery, align_up, explain, find_slots

MOSCOW = "Europe/Moscow"
MONDAY = date(2026, 12, 7)
HOUR = timedelta(hours=1)


def utc(hour: int, minute: int = 0, day: date = MONDAY) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


WINDOW = Interval(utc(0), utc(0, day=MONDAY + timedelta(days=1)))
# Monday 10:00-20:00 in Moscow: 07:00-17:00 UTC.
TUTOR = Person(
    Side.OWN, MOSCOW, rules=(Rule("hours", WorkingHours((DayWindow(0, time(10), time(20)),))),)
)
STUDENT = Person(
    Side.PARTNER,
    MOSCOW,
    busy=(BusyInterval("pair", utc(9), utc(10, 30), "Матанализ"),),
    rules=(Rule("buffer", Buffer(30)),),
)


def query(**overrides: object) -> SlotQuery:
    fields: dict[str, object] = {
        "window": WINDOW,
        "duration": HOUR,
        "lesson_format": LessonFormat.ONLINE,
        "timezone": MOSCOW,
    }
    fields.update(overrides)
    return SlotQuery(**fields)  # type: ignore[arg-type]


def starts(slots: object) -> list[str]:
    return [slot.interval.start.strftime("%H:%M") for slot in slots]  # type: ignore[attr-defined]


def test_query_validation() -> None:
    with pytest.raises(ValueError, match="last"):
        query(duration=timedelta(0))
    with pytest.raises(ValueError, match="divide an hour"):
        query(step=timedelta(minutes=25))


def test_open_time_of_both_sides() -> None:
    result = find_slots(query(), [TUTOR, STUDENT])
    # The class ends at 10:30, the buffer at 11:00; working hours end at 17:00.
    assert [(i.start, i.end) for i in result.free] == [(utc(7), utc(9)), (utc(11), utc(17))]
    assert starts(result.slots) == [
        "07:00", "07:30", "08:00",
        *[f"{hour:02d}:{minute:02d}" for hour in range(11, 16) for minute in (0, 30)],
        "16:00",
    ]  # fmt: skip
    assert all(slot.penalty == 0 for slot in result.slots)
    assert not result.truncated


def test_free_keeps_only_stretches_long_enough() -> None:
    result = find_slots(query(duration=timedelta(hours=3)), [TUTOR, STUDENT])
    assert [(i.start, i.end) for i in result.free] == [(utc(11), utc(17))]


def test_zones_carry_reasons_of_both_sides() -> None:
    result = find_slots(query(), [TUTOR, STUDENT])
    kinds = {(zone.reason.side, zone.reason.kind) for zone in result.zones}
    assert kinds == {
        (Side.OWN, ZoneKind.WORKING_HOURS),
        (Side.PARTNER, ZoneKind.BUSY),
        (Side.PARTNER, ZoneKind.BUFFER),
    }
    assert all(WINDOW.contains(zone.interval) for zone in result.zones)


def test_soft_rules_lower_the_score_once_per_rule() -> None:
    late = Rule("late", WorkingHours((DayWindow(0, time(10), time(18)),)), hard=False, weight=2)
    monday = Rule("monday", DaysOff(weekdays=frozenset({0})), hard=False, weight=5)
    tutor = Person(Side.OWN, MOSCOW, rules=(*TUTOR.rules, late, monday))
    result = find_slots(query(), [tutor, STUDENT])
    penalties = {slot.interval.start.strftime("%H:%M"): slot.penalty for slot in result.slots}
    # After 18:00 Moscow (15:00 UTC) the soft working hours are broken too.
    assert penalties["14:00"] == 5
    assert penalties["14:30"] == 7
    assert penalties["16:00"] == 7
    reasons = next(slot for slot in result.slots if slot.penalty == 7).reasons
    assert {reason.rule_id for reason in reasons} == {"late", "monday"}


def test_past_time_is_closed() -> None:
    result = find_slots(query(now=utc(12, 10)), [TUTOR, STUDENT])
    assert starts(result.slots)[0] == "12:30"
    past = [zone.interval for zone in result.zones if zone.reason.kind is ZoneKind.PAST]
    assert past == [Interval(WINDOW.start, utc(12, 10))]
    # Asking at the very start of the window: nothing is past yet.
    early = find_slots(query(now=utc(0)), [TUTOR])
    assert all(zone.reason.kind is not ZoneKind.PAST for zone in early.zones)


def test_limit_truncates() -> None:
    result = find_slots(query(limit=3), [TUTOR])
    assert starts(result.slots) == ["07:00", "07:30", "08:00"]
    assert result.truncated


def test_nobody_with_rules_is_free_all_window() -> None:
    result = find_slots(query(step=HOUR), [Person(Side.OWN, MOSCOW)])
    assert len(result.slots) == 24
    assert result.free.total == timedelta(days=1)


def test_lessons_need_a_break() -> None:
    tutor = Person(
        Side.OWN,
        MOSCOW,
        lessons=(Interval(utc(12), utc(13)),),
        rules=(*TUTOR.rules, Rule("break", MinBreak(15))),
    )
    result = find_slots(query(), [tutor])
    assert "11:00" not in starts(result.slots)  # would end at 12:00, inside the break
    assert "13:00" not in starts(result.slots)
    assert {"10:30", "13:30"} <= set(starts(result.slots))


class TestAlignment:
    def test_grid_of_the_local_wall_clock(self) -> None:
        # India is UTC+5:30: an hour grid there is at :30 UTC.
        kolkata = ZoneInfo("Asia/Kolkata")
        assert align_up(utc(7, 10), HOUR, kolkata) == utc(7, 30)
        assert align_up(utc(7, 30), HOUR, kolkata) == utc(7, 30)
        assert align_up(utc(7, 10), timedelta(minutes=15), ZoneInfo(MOSCOW)) == utc(7, 15)

    def test_seconds_round_up(self) -> None:
        assert align_up(utc(7) + timedelta(seconds=1), HOUR, ZoneInfo(MOSCOW)) == utc(8)

    def test_slots_follow_the_grid_after_an_odd_start(self) -> None:
        student = Person(
            Side.PARTNER, MOSCOW, busy=(BusyInterval("x", utc(6), utc(8, 10), "Пара"),)
        )
        assert starts(find_slots(query(), [TUTOR, student]).slots)[:2] == ["08:30", "09:00"]


class TestExplain:
    def test_closed_by_a_class_and_a_buffer(self) -> None:
        verdict = explain(utc(10), HOUR, LessonFormat.ONLINE, [TUTOR, STUDENT])
        assert not verdict.available
        assert [(r.kind, r.side, r.title) for r in verdict.reasons] == [
            (ZoneKind.BUSY, Side.PARTNER, "Матанализ"),
            (ZoneKind.BUFFER, Side.PARTNER, "Матанализ"),
        ]

    def test_outside_working_hours(self) -> None:
        verdict = explain(utc(16, 30), HOUR, LessonFormat.ONLINE, [TUTOR, STUDENT])
        assert not verdict.available
        assert [r.kind for r in verdict.reasons] == [ZoneKind.WORKING_HOURS]

    def test_open_slot_lists_soft_rules_heaviest_first(self) -> None:
        light = Rule("light", DaysOff(weekdays=frozenset({0})), hard=False, weight=1)
        heavy = Rule(
            "heavy", WorkingHours((DayWindow(0, time(15), time(18)),)), hard=False, weight=4
        )
        person = Person(Side.OWN, MOSCOW, rules=(light, heavy))
        verdict = explain(utc(8), HOUR, LessonFormat.ONLINE, [person])
        assert verdict.available
        assert verdict.penalty == 5
        assert [r.rule_id for r in verdict.reasons] == ["heavy", "light"]

    def test_past(self) -> None:
        verdict = explain(utc(8), HOUR, LessonFormat.ONLINE, [TUTOR], now=utc(8, 30))
        assert [r.kind for r in verdict.reasons] == [ZoneKind.PAST]


# Property: whatever the timetable, the slots are open, on the grid and agree with explain.

busy_blocks = st.lists(
    st.tuples(st.integers(0, 24 * 4 - 1), st.integers(1, 12)).map(
        lambda pair: BusyInterval(
            f"b{pair[0]}",
            WINDOW.start + timedelta(minutes=15 * pair[0]),
            WINDOW.start + timedelta(minutes=15 * (pair[0] + pair[1])),
            "Пара",
        )
    ),
    max_size=6,
)


@settings(max_examples=60, deadline=None)
@given(
    tutor_busy=busy_blocks,
    student_busy=busy_blocks,
    buffer=st.integers(0, 90),
    duration=st.sampled_from([30, 45, 60, 90]),
    timezone=st.sampled_from([MOSCOW, "Europe/Berlin", "Asia/Kolkata", "America/New_York"]),
)
def test_slots_are_open_and_agree_with_explain(
    tutor_busy: list[BusyInterval],
    student_busy: list[BusyInterval],
    buffer: int,
    duration: int,
    timezone: str,
) -> None:
    tutor = Person(Side.OWN, MOSCOW, busy=tuple(tutor_busy), rules=TUTOR.rules)
    student = Person(
        Side.PARTNER,
        timezone,
        busy=tuple(student_busy),
        rules=(Rule("buffer", Buffer(buffer)), Rule("soft", MinBreak(10), hard=False)),
    )
    people = [tutor, student]
    length = timedelta(minutes=duration)
    result = find_slots(query(duration=length), people)
    closed = [zone.interval for zone in result.zones if zone.reason.hard]
    for slot in result.slots:
        assert slot.interval.duration == length
        assert WINDOW.contains(slot.interval)
        assert result.free.covers(slot.interval)
        assert not any(slot.interval.overlaps(zone) for zone in closed)
        assert slot.interval.start.astimezone(ZoneInfo(MOSCOW)).minute in {0, 30}
        verdict = explain(slot.interval.start, length, LessonFormat.ONLINE, people)
        assert verdict.available
        assert verdict.penalty == slot.penalty
    for stretch in result.free:
        assert stretch.duration >= length
        assert not any(stretch.overlaps(zone) for zone in closed)
