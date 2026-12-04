"""What an imported iCalendar feed turns into: recurrences, overrides, zones, junk."""

from datetime import UTC, datetime

import pytest
from icalendar import Calendar

from app.domain.ics import (
    IcsError,
    IcsExpansion,
    calendar_name,
    expand_ics,
    looks_online,
    parse_calendar,
)


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def calendar(*events: str, header: str = "") -> Calendar:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//StudyMates tests//EN"]
    lines += header.split()
    for event in events:
        lines += ["BEGIN:VEVENT", *(line.strip() for line in event.strip().splitlines())]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return parse_calendar("\r\n".join(lines) + "\r\n")


WEEKLY_IN_MOSCOW = """
    UID:algebra
    SUMMARY:Алгебра
    LOCATION:ауд. 512
    DTSTART;TZID=Europe/Moscow:20260907T090000
    DTEND;TZID=Europe/Moscow:20260907T103000
    RRULE:FREQ=WEEKLY;COUNT=4
"""

SEPTEMBER = (utc(2026, 9, 1), utc(2026, 10, 1))


def expand(
    cal: Calendar, start: datetime = SEPTEMBER[0], end: datetime = SEPTEMBER[1]
) -> IcsExpansion:
    return expand_ics(cal, start, end, timezone="Europe/Moscow")


class TestRecurrence:
    def test_weekly_rule_with_a_time_zone(self) -> None:
        result = expand(calendar(WEEKLY_IN_MOSCOW))

        assert [b.starts_at for b in result.intervals] == [
            utc(2026, 9, 7, 6),
            utc(2026, 9, 14, 6),
            utc(2026, 9, 21, 6),
            utc(2026, 9, 28, 6),
        ]
        first = result.intervals[0]
        assert first.ends_at == utc(2026, 9, 7, 7, 30)
        assert first.title == "Алгебра"
        assert first.location == "ауд. 512"
        assert not first.online
        assert first.key == "algebra@20260907T060000Z"
        assert result.skipped == 0
        assert not result.truncated

    def test_excluded_date(self) -> None:
        event = WEEKLY_IN_MOSCOW + "EXDATE;TZID=Europe/Moscow:20260914T090000"

        result = expand(calendar(event))

        assert utc(2026, 9, 14, 6) not in [b.starts_at for b in result.intervals]
        assert len(result.intervals) == 3

    def test_moved_occurrence_keeps_its_key(self) -> None:
        moved = """
            UID:algebra
            SUMMARY:Алгебра (перенос)
            RECURRENCE-ID;TZID=Europe/Moscow:20260914T090000
            DTSTART;TZID=Europe/Moscow:20260915T120000
            DTEND;TZID=Europe/Moscow:20260915T133000
        """

        result = expand(calendar(WEEKLY_IN_MOSCOW, moved))

        by_key = {b.key: b for b in result.intervals}
        assert by_key["algebra@20260914T060000Z"].starts_at == utc(2026, 9, 15, 9)
        assert by_key["algebra@20260914T060000Z"].title == "Алгебра (перенос)"
        assert len(result.intervals) == 4

    def test_cancelled_occurrence_is_not_busy(self) -> None:
        cancelled = """
            UID:algebra
            STATUS:CANCELLED
            RECURRENCE-ID;TZID=Europe/Moscow:20260921T090000
            DTSTART;TZID=Europe/Moscow:20260921T090000
            DTEND;TZID=Europe/Moscow:20260921T103000
        """

        result = expand(calendar(WEEKLY_IN_MOSCOW, cancelled))

        assert len(result.intervals) == 3
        assert result.skipped == 1

    def test_single_event_is_keyed_by_uid(self) -> None:
        before = """
            UID:exam
            DTSTART:20260910T100000Z
            DTEND:20260910T120000Z
        """
        moved = before.replace("20260910T10", "20260911T10").replace("20260910T12", "20260911T12")

        [first] = expand(calendar(before)).intervals
        [second] = expand(calendar(moved)).intervals

        assert first.key == second.key == "exam"

    def test_duration_instead_of_end(self) -> None:
        event = """
            UID:lab
            DTSTART:20260910T100000Z
            DURATION:PT1H30M
        """

        [busy] = expand(calendar(event)).intervals

        assert busy.ends_at == utc(2026, 9, 10, 11, 30)

    def test_window_cuts_by_overlap(self) -> None:
        result = expand(calendar(WEEKLY_IN_MOSCOW), utc(2026, 9, 14, 7), utc(2026, 9, 21, 6))

        # The class on the 14th is still running at 07:00; the one on the 21st starts at 06:00.
        assert [b.starts_at for b in result.intervals] == [utc(2026, 9, 14, 6)]


class TestOnline:
    @pytest.mark.parametrize(
        "location",
        [
            "https://us06web.zoom.us/j/123",
            "Онлайн",
            "ОНЛАЙН (MS Teams)",
            "online",
            "Дистанционно",
            "удалённо",
            "Zoom",
            "www.example.com/room",
        ],
    )
    def test_a_link_or_a_word_means_online(self, location: str) -> None:
        assert looks_online(location)

    @pytest.mark.parametrize("location", [None, "", "ауд. 512", "Покровский бульвар, 11, R404"])
    def test_a_room_is_in_person(self, location: str | None) -> None:
        assert not looks_online(location)

    def test_imported_event_is_marked(self) -> None:
        event = WEEKLY_IN_MOSCOW.replace("ауд. 512", "Онлайн, ссылка в LMS")
        result = expand(calendar(event))
        assert all(interval.online for interval in result.intervals)


class TestTimeZones:
    def test_floating_time_is_read_in_the_source_zone(self) -> None:
        event = """
            UID:floating
            DTSTART:20260908T090000
            DTEND:20260908T100000
        """

        [moscow] = expand_ics(calendar(event), *SEPTEMBER, timezone="Europe/Moscow").intervals
        [tokyo] = expand_ics(calendar(event), *SEPTEMBER, timezone="Asia/Tokyo").intervals

        assert moscow.starts_at == utc(2026, 9, 8, 6)
        assert tokyo.starts_at == utc(2026, 9, 8, 0)

    def test_utc_time_ignores_the_source_zone(self) -> None:
        event = """
            UID:utc
            DTSTART:20260908T090000Z
            DTEND:20260908T100000Z
        """

        [busy] = expand_ics(calendar(event), *SEPTEMBER, timezone="Asia/Tokyo").intervals

        assert busy.starts_at == utc(2026, 9, 8, 9)

    def test_x_wr_timezone_keeps_wall_time_across_daylight_saving(self) -> None:
        # Google Calendar exports times in UTC and names the zone in X-WR-TIMEZONE.
        # 18:00 in Berlin stays 18:00 after the clocks go back on 25 October.
        event = """
            UID:google
            DTSTART:20261019T160000Z
            DTEND:20261019T170000Z
            RRULE:FREQ=WEEKLY;COUNT=2
        """

        result = expand(
            calendar(event, header="X-WR-TIMEZONE:Europe/Berlin"),
            utc(2026, 10, 1),
            utc(2026, 11, 1),
        )

        assert [b.starts_at for b in result.intervals] == [
            utc(2026, 10, 19, 16),
            utc(2026, 10, 26, 17),
        ]


class TestNotBusy:
    def test_all_day_and_free_events_are_skipped(self) -> None:
        holiday = """
            UID:holiday
            SUMMARY:День знаний
            DTSTART;VALUE=DATE:20260901
            DTEND;VALUE=DATE:20260902
        """
        reminder = """
            UID:free
            TRANSP:TRANSPARENT
            DTSTART:20260902T090000Z
            DTEND:20260902T100000Z
        """
        empty = """
            UID:empty
            DTSTART:20260903T090000Z
        """

        result = expand(calendar(holiday, reminder, empty))

        assert result.intervals == []
        assert result.skipped == 3

    def test_duplicate_events_are_kept_once(self) -> None:
        result = expand(calendar(WEEKLY_IN_MOSCOW, WEEKLY_IN_MOSCOW))

        assert len(result.intervals) == 4

    def test_event_without_uid_gets_a_stable_key(self) -> None:
        event = """
            SUMMARY:Консультация
            DTSTART:20260910T100000Z
            DTEND:20260910T110000Z
        """

        [first] = expand(calendar(event)).intervals
        [second] = expand(calendar(event)).intervals

        assert first.key == second.key
        assert first.key.startswith("no-uid-")

    def test_runaway_rule_is_cut(self) -> None:
        event = """
            UID:spam
            DTSTART:20260901T000000Z
            DTEND:20260901T000100Z
            RRULE:FREQ=MINUTELY
        """

        result = expand_ics(calendar(event), *SEPTEMBER, timezone="UTC", limit=10)

        assert len(result.intervals) == 10
        assert result.truncated


class TestParsing:
    @pytest.mark.parametrize(
        "content",
        ["", "hello", "BEGIN:VEVENT\r\nEND:VEVENT\r\n", "<html><body>Login</body></html>"],
    )
    def test_not_a_calendar(self, content: str) -> None:
        with pytest.raises(IcsError):
            parse_calendar(content)

    def test_calendar_name(self) -> None:
        assert calendar_name(calendar(header="X-WR-CALNAME:ИТМО")) == "ИТМО"
        assert calendar_name(calendar()) is None

    def test_bad_rule_does_not_break_the_rest(self) -> None:
        broken = """
            UID:broken
            DTSTART:20260910T100000Z
            DTEND:20260910T110000Z
            RRULE:FREQ=SOMETIMES
        """

        result = expand(calendar(WEEKLY_IN_MOSCOW, broken))

        assert [b.key.split("@")[0] for b in result.intervals] == ["algebra"] * 4
