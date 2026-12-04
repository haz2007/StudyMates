"""Odd and even weeks, terms, breaks and time zones of a weekly class schedule."""

from datetime import UTC, date, datetime, time
from uuid import uuid4

import pytest

from app.domain.schedule import (
    BusyInterval,
    DateRange,
    TemplateEntry,
    WeeklyTemplate,
    WeekParity,
    expand_template,
    runs_in_week,
    week_number,
    week_parity,
)

# Autumn term 2026: 1 September is a Tuesday, so week 1 is 31 Aug to 6 Sep.
TERM = DateRange(date(2026, 9, 1), date(2026, 12, 30))
ANCHOR = date(2026, 9, 1)


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def entry(
    weekday: int,
    start: str,
    end: str,
    weeks: WeekParity = WeekParity.EVERY,
    key: str = "e1",
    title: str = "Матанализ",
) -> TemplateEntry:
    return TemplateEntry(
        key=key,
        weekday=weekday,
        start=time.fromisoformat(start),
        end=time.fromisoformat(end),
        weeks=weeks,
        title=title,
    )


def template(
    *entries: TemplateEntry,
    timezone: str = "Europe/Moscow",
    term: DateRange = TERM,
    breaks: tuple[DateRange, ...] = (),
    anchor: date = ANCHOR,
) -> WeeklyTemplate:
    return WeeklyTemplate(
        timezone=timezone, term=term, parity_anchor=anchor, entries=entries, breaks=breaks
    )


class TestWeekParity:
    @pytest.mark.parametrize(
        ("day", "number"),
        [
            (date(2026, 8, 31), 1),  # Monday of the anchor week
            (date(2026, 9, 1), 1),
            (date(2026, 9, 6), 1),  # Sunday still belongs to week 1
            (date(2026, 9, 7), 2),
            (date(2026, 12, 31), 18),
            (date(2026, 8, 30), 0),  # the week before the anchor
            (date(2026, 8, 23), -1),
        ],
    )
    def test_week_number(self, day: date, number: int) -> None:
        assert week_number(day, ANCHOR) == number

    def test_parity_alternates_before_and_after_the_anchor(self) -> None:
        mondays = [date(2026, 8, 17), date(2026, 8, 24), date(2026, 8, 31), date(2026, 9, 7)]
        parities = [week_parity(day, ANCHOR) for day in mondays]
        # Weeks -1, 0, 1, 2.
        assert parities == [WeekParity.ODD, WeekParity.EVEN, WeekParity.ODD, WeekParity.EVEN]

    def test_parity_crosses_new_year(self) -> None:
        # 28 Dec 2026 is week 18 (even), 4 Jan 2027 is week 19 (odd): no reset on 1 January.
        assert week_parity(date(2026, 12, 28), ANCHOR) is WeekParity.EVEN
        assert week_parity(date(2027, 1, 4), ANCHOR) is WeekParity.ODD

    def test_any_day_of_week_one_is_a_valid_anchor(self) -> None:
        for anchor in (date(2026, 8, 31), date(2026, 9, 3), date(2026, 9, 6)):
            assert week_parity(date(2026, 9, 14), anchor) is WeekParity.ODD

    def test_every_week_runs_always(self) -> None:
        assert runs_in_week(WeekParity.EVERY, date(2026, 9, 7), ANCHOR)
        assert runs_in_week(WeekParity.ODD, date(2026, 9, 1), ANCHOR)
        assert not runs_in_week(WeekParity.ODD, date(2026, 9, 8), ANCHOR)
        assert runs_in_week(WeekParity.EVEN, date(2026, 9, 8), ANCHOR)


class TestExpandTemplate:
    def test_weekly_class_in_moscow_time(self) -> None:
        schedule = template(entry(0, "09:00", "10:30"))  # Mondays

        busy = expand_template(schedule, utc(2026, 9, 7), utc(2026, 9, 21))

        assert [(b.starts_at, b.ends_at) for b in busy] == [
            (utc(2026, 9, 7, 6, 0), utc(2026, 9, 7, 7, 30)),
            (utc(2026, 9, 14, 6, 0), utc(2026, 9, 14, 7, 30)),
        ]
        assert [b.key for b in busy] == ["e1@2026-09-07", "e1@2026-09-14"]

    def test_odd_and_even_weeks(self) -> None:
        schedule = template(
            entry(1, "10:40", "12:10", WeekParity.ODD, key="odd", title="Физика"),
            entry(1, "10:40", "12:10", WeekParity.EVEN, key="even", title="Химия"),
        )

        busy = expand_template(schedule, utc(2026, 9, 1), utc(2026, 9, 29))

        assert [(b.starts_at.date(), b.title) for b in busy] == [
            (date(2026, 9, 1), "Физика"),  # week 1
            (date(2026, 9, 8), "Химия"),  # week 2
            (date(2026, 9, 15), "Физика"),
            (date(2026, 9, 22), "Химия"),
        ]

    def test_term_limits_and_breaks(self) -> None:
        schedule = template(
            entry(3, "13:00", "14:30"),  # Thursdays
            term=DateRange(date(2026, 9, 1), date(2026, 9, 30)),
            breaks=(DateRange(date(2026, 9, 10), date(2026, 9, 17)),),
        )

        busy = expand_template(schedule, utc(2026, 8, 1), utc(2026, 11, 1))

        assert [b.starts_at.date() for b in busy] == [
            date(2026, 9, 3),
            # 10 and 17 September fall into the break: both ends are included.
            date(2026, 9, 24),
        ]

    def test_window_cuts_by_overlap(self) -> None:
        schedule = template(entry(0, "09:00", "10:30"))

        # A window that starts in the middle of the class still includes it.
        inside = expand_template(schedule, utc(2026, 9, 7, 7, 0), utc(2026, 9, 7, 8, 0))
        after = expand_template(schedule, utc(2026, 9, 7, 7, 30), utc(2026, 9, 7, 8, 0))

        assert len(inside) == 1
        assert after == []

    def test_late_class_in_vladivostok_falls_on_the_previous_utc_day(self) -> None:
        schedule = template(entry(0, "08:00", "09:30"), timezone="Asia/Vladivostok")

        [busy] = expand_template(schedule, utc(2026, 9, 6, 12), utc(2026, 9, 7, 12))

        # 08:00 on Monday in UTC+10 is 22:00 on Sunday in UTC.
        assert busy.starts_at == utc(2026, 9, 6, 22, 0)
        assert busy.key == "e1@2026-09-07"

    def test_daylight_saving_time_abroad(self) -> None:
        # A student in Berlin: clocks go back on 25 October 2026.
        schedule = template(entry(0, "18:00", "19:00"), timezone="Europe/Berlin")

        busy = expand_template(schedule, utc(2026, 10, 19), utc(2026, 11, 2))

        # Same wall-clock time, different UTC time before and after the change.
        assert [b.starts_at for b in busy] == [utc(2026, 10, 19, 16), utc(2026, 10, 26, 17)]

    def test_time_skipped_by_spring_forward_is_still_defined(self) -> None:
        # 29 March 2026, Berlin: 02:00 jumps to 03:00. A class at 02:30 does not exist.
        schedule = template(
            entry(6, "02:30", "04:00"),
            timezone="Europe/Berlin",
            term=DateRange(date(2026, 3, 1), date(2026, 4, 30)),
            anchor=date(2026, 3, 2),
        )

        [busy] = expand_template(schedule, utc(2026, 3, 28), utc(2026, 3, 30))

        assert busy.starts_at == utc(2026, 3, 29, 1, 30)
        assert busy.ends_at == utc(2026, 3, 29, 2, 0)

    def test_results_are_sorted(self) -> None:
        schedule = template(
            entry(0, "12:00", "13:00", key="late"),
            entry(0, "09:00", "10:00", key="early"),
        )

        busy = expand_template(schedule, utc(2026, 9, 7), utc(2026, 9, 8))

        assert [b.key for b in busy] == ["early@2026-09-07", "late@2026-09-07"]


class TestValidation:
    def test_class_cannot_end_before_it_starts(self) -> None:
        with pytest.raises(ValueError, match="end after"):
            entry(0, "10:00", "09:00")

    def test_weekday_range(self) -> None:
        with pytest.raises(ValueError, match="weekday"):
            entry(7, "09:00", "10:00")

    def test_date_range_order(self) -> None:
        with pytest.raises(ValueError, match="end before"):
            DateRange(date(2026, 9, 2), date(2026, 9, 1))

    def test_busy_interval_needs_aware_datetimes(self) -> None:
        with pytest.raises(ValueError, match="aware"):
            BusyInterval("k", datetime(2026, 9, 1, 9), datetime(2026, 9, 1, 10), "x")

    def test_place_is_kept(self) -> None:
        place = uuid4()
        schedule = template(
            TemplateEntry("e", 0, time(9), time(10), WeekParity.EVERY, "Лекция", place)
        )

        [busy] = expand_template(schedule, utc(2026, 9, 7), utc(2026, 9, 8))

        assert busy.place_id == place

    def test_online_flag_is_kept(self) -> None:
        schedule = template(
            TemplateEntry("e", 0, time(9), time(10), WeekParity.EVERY, "Семинар", online=True)
        )

        [busy] = expand_template(schedule, utc(2026, 9, 7), utc(2026, 9, 8))

        assert busy.online
