"""Each rule turns into the right zones: local days, midnight, time zones, daylight saving."""

from datetime import UTC, date, datetime, time, timedelta
from uuid import uuid4

import pytest

from app.domain.intervals import Interval, IntervalSet
from app.domain.rules import (
    Buffer,
    ClassFilter,
    DailyLimit,
    DateSpan,
    DaysOff,
    DayWindow,
    LessonFormat,
    MinBreak,
    OnlineOnly,
    Person,
    PlaceMinutes,
    Rule,
    RuleParams,
    Side,
    Travel,
    WorkingHours,
    ZoneKind,
    person_zones,
)
from app.domain.schedule import BusyInterval

MOSCOW = "Europe/Moscow"  # UTC+3 all year
BERLIN = "Europe/Berlin"  # UTC+1, UTC+2 in summer
MONDAY = date(2026, 12, 7)
CAMPUS = uuid4()
DORM = uuid4()


def utc(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


def day_window(day: date, days: int = 1) -> Interval:
    return Interval(utc(day, 0), utc(day + timedelta(days=days), 0))


def block(
    start: datetime,
    end: datetime,
    place_id: object = None,
    title: str = "Пара",
    *,
    online: bool = False,
) -> BusyInterval:
    return BusyInterval(
        f"b-{start.isoformat()}",
        start,
        end,
        title,
        place_id=place_id,  # type: ignore[arg-type]
        online=online,
    )


def closed(
    params: RuleParams,
    window: Interval,
    *,
    timezone: str = MOSCOW,
    busy: tuple[BusyInterval, ...] = (),
    lessons: tuple[Interval, ...] = (),
    lesson_format: LessonFormat = LessonFormat.ONLINE,
) -> list[Interval]:
    """The intervals the rule closes, without busy blocks and lessons themselves."""
    person = Person(Side.OWN, timezone, busy=busy, lessons=lessons, rules=(Rule("r", params),))
    zones = person_zones(person, window, lesson_format)
    return [
        zone.interval for zone in zones if zone.reason.kind not in {ZoneKind.BUSY, ZoneKind.LESSON}
    ]


class TestValidation:
    def test_day_window(self) -> None:
        with pytest.raises(ValueError, match="weekday"):
            DayWindow(7, time(10), time(12))
        with pytest.raises(ValueError, match="end after"):
            DayWindow(0, time(12), time(10))
        assert DayWindow(0, time(20), time(0)).end == time(0)  # until midnight

    def test_date_span(self) -> None:
        with pytest.raises(ValueError, match="before it starts"):
            DateSpan(date(2027, 1, 8), date(2027, 1, 1))
        span = DateSpan(date(2027, 1, 1), date(2027, 1, 8))
        assert date(2027, 1, 8) in span
        assert date(2027, 1, 9) not in span
        assert "2027-01-01" not in span

    def test_rule_kind_comes_from_params(self) -> None:
        assert Rule("r", MinBreak(15)).kind.value == "min_break"


class TestWorkingHours:
    def test_closes_everything_outside_the_windows(self) -> None:
        # Monday 10:00-20:00 in Moscow is 07:00-17:00 UTC; Tuesday has no window.
        rule = WorkingHours((DayWindow(0, time(10), time(20)),))
        assert closed(rule, day_window(MONDAY, days=2)) == [
            Interval(utc(MONDAY, 0), utc(MONDAY, 7)),
            Interval(utc(MONDAY, 17), utc(MONDAY + timedelta(days=2), 0)),
        ]

    def test_window_until_midnight(self) -> None:
        # Until 24:00 Moscow is 21:00 UTC; the next local day is closed from its start.
        rule = WorkingHours((DayWindow(0, time(18), time(0)),))
        assert closed(rule, day_window(MONDAY)) == [
            Interval(utc(MONDAY, 0), utc(MONDAY, 15)),
            Interval(utc(MONDAY, 21), utc(MONDAY + timedelta(days=1), 0)),
        ]

    def test_windows_of_one_day_and_across_midnight_join(self) -> None:
        # Monday until midnight and Tuesday from midnight make one open stretch.
        rule = WorkingHours(
            (
                DayWindow(0, time(9), time(12)),
                DayWindow(0, time(14), time(0)),
                DayWindow(1, time(0), time(2)),
            )
        )
        window = Interval(utc(MONDAY, 0), utc(MONDAY, 23, 59))
        # Open from 14:00 Monday to 02:00 Tuesday in Moscow: 11:00-23:00 UTC in one piece.
        assert closed(rule, window) == [
            Interval(utc(MONDAY, 0), utc(MONDAY, 6)),
            Interval(utc(MONDAY, 9), utc(MONDAY, 11)),
            Interval(utc(MONDAY, 23), utc(MONDAY, 23, 59)),
        ]

    def test_read_in_the_owner_time_zone_across_daylight_saving(self) -> None:
        # Berlin moves to summer time on 28 March 2027: 15:00-21:00 local is 14:00-20:00 UTC
        # on Saturday and 13:00-19:00 UTC on Sunday.
        saturday = date(2027, 3, 27)
        sunday = date(2027, 3, 28)
        rule = WorkingHours((DayWindow(5, time(15), time(21)), DayWindow(6, time(15), time(21))))
        window = day_window(saturday, 2)
        open_time = IntervalSet(closed(rule, window, timezone=BERLIN)).complement(window)
        assert open_time.intervals == (
            Interval(utc(saturday, 14), utc(saturday, 20)),
            Interval(utc(sunday, 13), utc(sunday, 19)),
        )

    def test_window_inside_the_skipped_hour_has_no_time(self) -> None:
        # 02:00-03:00 does not exist in Berlin on 28 March 2027: the whole day is closed.
        sunday = date(2027, 3, 28)
        rule = WorkingHours((DayWindow(6, time(2), time(3)),))
        assert closed(rule, day_window(sunday), timezone=BERLIN) == [day_window(sunday)]


class TestDaysOff:
    def test_weekdays_and_dates_close_whole_local_days(self) -> None:
        rule = DaysOff(
            weekdays=frozenset({6}),
            dates=(DateSpan(date(2026, 12, 31), date(2027, 1, 1), "Новый год"),),
        )
        window = Interval(utc(date(2026, 12, 27), 0), utc(date(2027, 1, 3), 0))
        # Moscow days start at 21:00 UTC the evening before; each day is its own zone.
        assert IntervalSet(closed(rule, window)).intervals == (
            Interval(window.start, utc(date(2026, 12, 27), 21)),
            Interval(utc(date(2026, 12, 30), 21), utc(date(2027, 1, 1), 21)),
            Interval(utc(date(2027, 1, 2), 21), window.end),
        )

    def test_title_of_the_date_span_is_the_reason(self) -> None:
        rule = DaysOff(dates=(DateSpan(MONDAY, MONDAY, "Конференция"),))
        person = Person(Side.OWN, MOSCOW, rules=(Rule("off", rule),))
        zones = person_zones(person, day_window(MONDAY), LessonFormat.ONLINE)
        assert [zone.reason.title for zone in zones] == ["Конференция"]

    def test_day_of_a_daylight_saving_change_is_23_hours(self) -> None:
        sunday = date(2027, 3, 28)
        window = day_window(sunday - timedelta(days=1), 3)
        zones = closed(DaysOff(weekdays=frozenset({6})), window, timezone=BERLIN)
        assert zones == [Interval(utc(sunday - timedelta(days=1), 23), utc(sunday, 22))]
        assert zones[0].duration == timedelta(hours=23)


class TestBuffer:
    def test_after_each_busy_block_with_minutes_per_place(self) -> None:
        busy = (
            block(utc(MONDAY, 6), utc(MONDAY, 7, 30), place_id=CAMPUS),
            block(utc(MONDAY, 10), utc(MONDAY, 11), place_id=DORM),
            block(utc(MONDAY, 12), utc(MONDAY, 13)),
        )
        rule = Buffer(30, places=(PlaceMinutes(CAMPUS, 60), PlaceMinutes(DORM, 0)))
        assert closed(rule, day_window(MONDAY), busy=busy) == [
            Interval(utc(MONDAY, 7, 30), utc(MONDAY, 8, 30)),
            Interval(utc(MONDAY, 13), utc(MONDAY, 13, 30)),
        ]

    def test_only_after_the_chosen_classes(self) -> None:
        in_person = block(utc(MONDAY, 9), utc(MONDAY, 10))
        online = block(utc(MONDAY, 12), utc(MONDAY, 13), online=True)
        busy = (in_person, online)
        window = day_window(MONDAY)
        after_in_person = Interval(utc(MONDAY, 10), utc(MONDAY, 10, 30))
        after_online = Interval(utc(MONDAY, 13), utc(MONDAY, 13, 30))
        assert closed(Buffer(30), window, busy=busy) == [after_in_person, after_online]
        offline_only = Buffer(30, classes=ClassFilter.OFFLINE)
        assert closed(offline_only, window, busy=busy) == [after_in_person]
        online_only = Buffer(30, classes=ClassFilter.ONLINE)
        assert closed(online_only, window, busy=busy) == [after_online]

    def test_names_the_class_it_follows(self) -> None:
        busy = (block(utc(MONDAY, 9), utc(MONDAY, 10), title="Матанализ"),)
        person = Person(Side.OWN, MOSCOW, busy=busy, rules=(Rule("r", Buffer(30)),))
        zones = person_zones(person, day_window(MONDAY), LessonFormat.ONLINE)
        assert [(zone.reason.kind, zone.reason.title) for zone in zones] == [
            (ZoneKind.BUSY, "Матанализ"),
            (ZoneKind.BUFFER, "Матанализ"),
        ]

    def test_buffer_of_a_block_before_the_window_reaches_into_it(self) -> None:
        busy = (block(utc(MONDAY, 22), utc(MONDAY, 23, 30)),)
        window = day_window(MONDAY + timedelta(days=1))
        assert closed(Buffer(60), window, busy=busy) == [
            Interval(window.start, utc(window.start.date(), 0, 30))
        ]


class TestTravel:
    def test_offline_needs_time_to_get_there_and_back(self) -> None:
        busy = (block(utc(MONDAY, 9), utc(MONDAY, 10), place_id=CAMPUS),)
        rule = Travel(20, places=(PlaceMinutes(CAMPUS, 45),))
        assert closed(rule, day_window(MONDAY), busy=busy, lesson_format=LessonFormat.OFFLINE) == [
            Interval(utc(MONDAY, 8, 15), utc(MONDAY, 9)),
            Interval(utc(MONDAY, 10), utc(MONDAY, 10, 45)),
        ]

    def test_an_online_lesson_after_an_in_person_class_still_needs_travel(self) -> None:
        busy = (block(utc(MONDAY, 9), utc(MONDAY, 10)),)
        assert closed(Travel(30), day_window(MONDAY), busy=busy) == [
            Interval(utc(MONDAY, 8, 30), utc(MONDAY, 9)),
            Interval(utc(MONDAY, 10), utc(MONDAY, 10, 30)),
        ]

    def test_nobody_travels_between_an_online_class_and_an_online_lesson(self) -> None:
        busy = (block(utc(MONDAY, 9), utc(MONDAY, 10), online=True),)
        window = day_window(MONDAY)
        assert closed(Travel(30), window, busy=busy) == []
        # To an in-person lesson one still has to get there from the call.
        assert closed(Travel(30), window, busy=busy, lesson_format=LessonFormat.OFFLINE) == [
            Interval(utc(MONDAY, 8, 30), utc(MONDAY, 9)),
            Interval(utc(MONDAY, 10), utc(MONDAY, 10, 30)),
        ]

    def test_only_around_the_chosen_classes(self) -> None:
        busy = (
            block(utc(MONDAY, 9), utc(MONDAY, 10)),
            block(utc(MONDAY, 12), utc(MONDAY, 13), online=True),
        )
        rule = Travel(30, classes=ClassFilter.OFFLINE)
        assert closed(rule, day_window(MONDAY), busy=busy, lesson_format=LessonFormat.OFFLINE) == [
            Interval(utc(MONDAY, 8, 30), utc(MONDAY, 9)),
            Interval(utc(MONDAY, 10), utc(MONDAY, 10, 30)),
        ]

    def test_zero_minutes_close_nothing(self) -> None:
        busy = (block(utc(MONDAY, 9), utc(MONDAY, 10), place_id=DORM),)
        rule = Travel(30, places=(PlaceMinutes(DORM, 0),))
        assert closed(rule, day_window(MONDAY), busy=busy, lesson_format=LessonFormat.OFFLINE) == []


class TestOnlineOnly:
    def test_closes_the_day_for_offline_lessons_only(self) -> None:
        rule = OnlineOnly(frozenset({0}))
        window = day_window(MONDAY)
        assert closed(rule, window) == []
        assert closed(rule, window, lesson_format=LessonFormat.OFFLINE) == [
            Interval(window.start, utc(MONDAY, 21))
        ]


class TestLessons:
    LESSONS = (
        Interval(utc(MONDAY, 7), utc(MONDAY, 8)),
        Interval(utc(MONDAY, 12), utc(MONDAY, 13)),
        # 23:30 Moscow on Monday is 20:30 UTC: still Monday's lesson.
        Interval(utc(MONDAY, 20, 30), utc(MONDAY, 21, 30)),
    )

    def test_daily_limit_closes_a_full_local_day(self) -> None:
        window = day_window(MONDAY, days=2)
        monday_in_moscow = Interval(window.start, utc(MONDAY, 21))
        assert closed(DailyLimit(3), window, lessons=self.LESSONS) == [monday_in_moscow]
        assert closed(DailyLimit(4), window, lessons=self.LESSONS) == []

    def test_min_break_around_every_lesson(self) -> None:
        zones = closed(MinBreak(15), day_window(MONDAY), lessons=self.LESSONS[:2])
        assert zones == [
            Interval(utc(MONDAY, 6, 45), utc(MONDAY, 7)),
            Interval(utc(MONDAY, 8), utc(MONDAY, 8, 15)),
            Interval(utc(MONDAY, 11, 45), utc(MONDAY, 12)),
            Interval(utc(MONDAY, 13), utc(MONDAY, 13, 15)),
        ]


def test_busy_blocks_and_lessons_are_hard_zones_with_titles() -> None:
    person = Person(
        Side.PARTNER,
        MOSCOW,
        busy=(block(utc(MONDAY, 9), utc(MONDAY, 10), title="Матанализ"),),
        lessons=(Interval(utc(MONDAY, 12), utc(MONDAY, 13)),),
    )
    zones = person_zones(person, day_window(MONDAY), LessonFormat.ONLINE)
    assert [(zone.reason.kind, zone.reason.title, zone.reason.hard) for zone in zones] == [
        (ZoneKind.BUSY, "Матанализ", True),
        (ZoneKind.LESSON, None, True),
    ]
    assert {zone.reason.side for zone in zones} == {Side.PARTNER}


def test_soft_rule_zones_carry_the_weight() -> None:
    rule = Rule("sunday", DaysOff(weekdays=frozenset({0})), hard=False, weight=4)
    zones = person_zones(
        Person(Side.OWN, MOSCOW, rules=(rule,)), day_window(MONDAY), LessonFormat.ONLINE
    )
    assert [(zone.reason.hard, zone.reason.weight, zone.reason.rule_id) for zone in zones] == [
        (False, 4, "sunday")
    ]
