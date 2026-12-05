"""Busy time through the API: templates, ICS import, sync changes, who sees what."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations import ics_fetch
from app.integrations.ics_fetch import FetchedFeed, IcsFetchError
from app.models import ScheduleSource
from app.services.schedule_sync import due_source_ids, sync_by_id
from tests.conftest import ClientFactory
from tests.helpers import MINOR_BIRTH_DATE, accept, invite_student, register, tutor_with_student

TODAY = datetime.now(UTC).date()
# Next Monday: busy blocks are kept from yesterday on, so the tests look ahead.
MONDAY = TODAY - timedelta(days=TODAY.weekday()) + timedelta(weeks=1)


def template(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name": "Пары",
        "timezone": "Europe/Moscow",
        "term_start": (MONDAY - timedelta(weeks=2)).isoformat(),
        "term_end": (MONDAY + timedelta(weeks=10)).isoformat(),
        "entries": [
            {"weekday": 0, "starts_at": "09:00", "ends_at": "10:30", "title": "Матанализ"},
            {
                "weekday": 2,
                "starts_at": "12:00",
                "ends_at": "13:30",
                "weeks": "odd",
                "title": "Физика",
            },
        ],
        "breaks": [],
    }
    body.update(overrides)
    return body


def feed(*events: str) -> str:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//test//EN", "X-WR-CALNAME:ИТМО"]
    for event in events:
        lines += ["BEGIN:VEVENT", *event.split(), "END:VEVENT"]
    return "\r\n".join([*lines, "END:VCALENDAR"]) + "\r\n"


def event(uid: str, day: date, hour: int, summary: str = "Лекция") -> str:
    stamp = day.strftime("%Y%m%d")
    return (
        f"UID:{uid} SUMMARY:{summary} "
        f"DTSTART:{stamp}T{hour:02d}0000Z DTEND:{stamp}T{hour + 1:02d}0000Z"
    )


async def busy(client: AsyncClient, student_id: str | None = None) -> list[dict[str, Any]]:
    params = {
        "start": datetime.combine(MONDAY, datetime.min.time(), UTC).isoformat(),
        "end": datetime.combine(MONDAY + timedelta(weeks=2), datetime.min.time(), UTC).isoformat(),
    }
    if student_id:
        params["student_id"] = student_id
    response = await client.get("/api/schedule/busy", params=params)
    assert response.status_code == 200, response.text
    blocks: list[dict[str, Any]] = response.json()
    return blocks


class FakeFeeds:
    """Stands in for the network: what each link returns."""

    def __init__(self) -> None:
        self.content: dict[str, bytes | IcsFetchError] = {}
        self.calls: list[tuple[str, str | None]] = []

    async def __call__(
        self, url: str, *, etag: str | None = None, last_modified: str | None = None
    ) -> FetchedFeed:
        self.calls.append((url, etag))
        result = self.content[url]
        if isinstance(result, IcsFetchError):
            raise result
        return FetchedFeed(content=result, etag=f'"{len(self.calls)}"', last_modified=None)


@pytest.fixture
def feeds(monkeypatch: pytest.MonkeyPatch) -> FakeFeeds:
    fake = FakeFeeds()
    monkeypatch.setattr(ics_fetch, "fetch_ics", fake)
    return fake


class TestTemplate:
    async def test_weekly_template_becomes_busy_blocks(self, client: AsyncClient) -> None:
        await register(client, "tutor")

        response = await client.post("/api/schedule/sources/template", json=template())

        assert response.status_code == 201, response.text
        source = response.json()
        assert source["kind"] == "template"
        assert source["parity_anchor"] == source["term_start"]
        assert source["last_sync_changes"]["added"] > 0
        blocks = await busy(client)
        titles = [block["title"] for block in blocks]
        # Two Mondays; physics only in odd weeks: the term starts two weeks earlier, so
        # this week is week 3 (odd) and the next one is even.
        assert titles.count("Матанализ") == 2
        assert titles.count("Физика") == 1
        monday = next(block for block in blocks if block["title"] == "Матанализ")
        assert monday["starts_at"] == f"{MONDAY.isoformat()}T06:00:00Z"

    async def test_editing_a_class_updates_its_blocks(self, client: AsyncClient) -> None:
        await register(client, "tutor")
        source = (await client.post("/api/schedule/sources/template", json=template())).json()
        maths = next(e for e in source["entries"] if e["title"] == "Матанализ")

        body = template(
            entries=[{**maths, "starts_at": "10:40", "ends_at": "12:10"}],
            breaks=[
                {
                    "start_date": (MONDAY + timedelta(weeks=1)).isoformat(),
                    "end_date": (MONDAY + timedelta(weeks=1, days=6)).isoformat(),
                    "title": "Каникулы",
                }
            ],
        )
        del body["name"], body["timezone"]
        response = await client.put(f"/api/schedule/sources/{source['id']}/template", json=body)

        assert response.status_code == 200, response.text
        updated = response.json()
        assert [e["id"] for e in updated["entries"]] == [maths["id"]]
        assert updated["breaks"][0]["title"] == "Каникулы"
        changes = updated["last_sync_changes"]
        assert changes["updated"] > 0  # the same classes moved to 10:40
        assert changes["removed"] > 0  # physics is gone, the break week is free
        blocks = await busy(client)
        assert [(b["title"], b["starts_at"]) for b in blocks] == [
            ("Матанализ", f"{MONDAY.isoformat()}T07:40:00Z")
        ]

    async def test_marking_a_class_online_updates_its_blocks(self, client: AsyncClient) -> None:
        await register(client, "tutor")
        source = (await client.post("/api/schedule/sources/template", json=template())).json()
        assert all(entry["online"] is False for entry in source["entries"])
        assert all(block["online"] is False for block in await busy(client))

        entries = [{**e, "online": e["title"] == "Физика"} for e in source["entries"]]
        body = template(entries=entries)
        del body["name"], body["timezone"]
        response = await client.put(f"/api/schedule/sources/{source['id']}/template", json=body)

        assert response.status_code == 200, response.text
        updated = response.json()
        assert {e["title"]: e["online"] for e in updated["entries"]} == {
            "Матанализ": False,
            "Физика": True,
        }
        changes = updated["last_sync_changes"]
        assert changes["updated"] > 0
        assert changes["added"] == changes["removed"] == 0
        assert {(b["title"], b["online"]) for b in await busy(client)} == {
            ("Матанализ", False),
            ("Физика", True),
        }

    @pytest.mark.parametrize(
        "change",
        [
            {"term_end": "2020-01-01"},
            {"entries": [{"weekday": 7, "starts_at": "09:00", "ends_at": "10:00", "title": "x"}]},
            {"entries": [{"weekday": 0, "starts_at": "10:00", "ends_at": "09:00", "title": "x"}]},
            {"timezone": "Mars/Olympus"},
        ],
    )
    async def test_invalid_template(self, client: AsyncClient, change: dict[str, Any]) -> None:
        await register(client, "tutor")

        response = await client.post("/api/schedule/sources/template", json=template(**change))

        assert response.status_code == 422

    async def test_place_of_another_calendar_is_rejected(self, make_client: ClientFactory) -> None:
        first, second = make_client(), make_client()
        await register(first, "tutor")
        await register(second, "tutor")
        place = (await second.post("/api/schedule/places", json={"name": "Дом"})).json()

        response = await first.post(
            "/api/schedule/sources/template", json=template(default_place_id=place["id"])
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "place_not_found"


class TestIcs:
    async def test_import_by_link_and_resync(
        self, client: AsyncClient, feeds: FakeFeeds, session: AsyncSession
    ) -> None:
        await register(client, "student")
        url = "https://calendar.example/feed.ics"
        feeds.content[url] = feed(
            event("a", MONDAY, 8), event("b", MONDAY + timedelta(days=1), 9)
        ).encode()

        response = await client.post("/api/schedule/sources/ics", json={"url": f"webcal{url[5:]}"})

        assert response.status_code == 201, response.text
        source = response.json()
        assert source["kind"] == "ics_url"
        assert source["name"] == "ИТМО"
        assert source["ics_url"] == url
        assert source["last_sync_changes"]["added"] == 2

        # The university moved one class and cancelled the other, and added a new one.
        feeds.content[url] = feed(
            event("a", MONDAY, 10), event("c", MONDAY + timedelta(days=2), 9)
        ).encode()
        response = await client.post(f"/api/schedule/sources/{source['id']}/sync")
        # The first download was a moment ago: a manual re-sync waits a minute.
        assert response.status_code == 429
        await session.execute(
            update(ScheduleSource).values(last_attempt_at=datetime.now(UTC) - timedelta(hours=1))
        )
        await session.commit()

        response = await client.post(f"/api/schedule/sources/{source['id']}/sync")

        assert response.status_code == 200, response.text
        assert response.json()["last_sync_changes"] == {
            "added": 1,
            "updated": 1,
            "removed": 1,
            "skipped": 0,
            "truncated": False,
        }
        # The second request was conditional, with the ETag of the first answer.
        assert feeds.calls[-1] == (url, '"1"')
        assert [(b["title"], b["starts_at"][11:16]) for b in await busy(client)] == [
            ("Лекция", "10:00"),
            ("Лекция", "09:00"),
        ]

    async def test_bad_link_is_rejected_and_nothing_saved(
        self, client: AsyncClient, feeds: FakeFeeds
    ) -> None:
        await register(client, "tutor")
        feeds.content["https://intranet.example/x.ics"] = IcsFetchError(
            "blocked_address", "Links to private networks are not allowed"
        )
        feeds.content["https://example.com/page"] = b"<html>login</html>"

        blocked = await client.post(
            "/api/schedule/sources/ics", json={"url": "https://intranet.example/x.ics"}
        )
        not_ics = await client.post(
            "/api/schedule/sources/ics", json={"url": "https://example.com/page"}
        )
        invalid = await client.post("/api/schedule/sources/ics", json={"url": "file:///etc/passwd"})

        assert blocked.json()["error"]["code"] == "ics_blocked_address"
        assert not_ics.json()["error"]["code"] == "ics_not_ics"
        assert invalid.json()["error"]["code"] == "ics_invalid_url"
        assert (await client.get("/api/schedule")).json()["sources"] == []

    async def test_import_a_file(self, client: AsyncClient) -> None:
        await register(client, "tutor")
        content = feed(event("x", MONDAY + timedelta(days=3), 15, "Семинар"))

        response = await client.post(
            "/api/schedule/sources/ics", json={"content": content, "name": "Мой календарь"}
        )

        assert response.status_code == 201, response.text
        assert response.json()["kind"] == "ics_file"
        assert [b["title"] for b in await busy(client)] == ["Семинар"]

    async def test_calendar_lists_its_subjects_once(self, client: AsyncClient) -> None:
        await register(client, "tutor")
        await client.post("/api/schedule/sources/template", json=template())
        content = feed(
            event("a", MONDAY + timedelta(days=3), 15, "Семинар"),
            event("b", MONDAY + timedelta(days=4), 15, "Матанализ"),
        )
        await client.post("/api/schedule/sources/ics", json={"content": content})

        calendar = (await client.get("/api/schedule")).json()

        # One colour per subject: the template and the file share «Матанализ».
        assert calendar["subjects"] == ["Матанализ", "Семинар", "Физика"]

    async def test_link_or_content_but_not_both(self, client: AsyncClient) -> None:
        await register(client, "tutor")

        response = await client.post(
            "/api/schedule/sources/ics", json={"url": "https://a.example", "content": "x"}
        )

        assert response.status_code == 422


class TestAccess:
    async def test_tutor_sees_the_students_busy_time_but_cannot_edit(
        self, make_client: ClientFactory
    ) -> None:
        tutor, student = make_client(), make_client()
        me = await tutor_with_student(tutor, student)
        student_id = me["student"]["id"]
        source = (await student.post("/api/schedule/sources/template", json=template())).json()

        calendar = (await tutor.get("/api/schedule", params={"student_id": student_id})).json()
        blocks = await busy(tutor, student_id)
        edit = await tutor.patch(f"/api/schedule/sources/{source['id']}", json={"name": "x"})

        assert calendar["allowed_actions"] == ["calendar.view"]
        assert calendar["user_id"] == me["id"]
        assert [s["id"] for s in calendar["sources"]] == [source["id"]]
        assert len(blocks) == 3
        assert edit.status_code == 403

    async def test_private_feed_link_is_hidden_from_viewers(
        self, make_client: ClientFactory, feeds: FakeFeeds
    ) -> None:
        tutor, student = make_client(), make_client()
        me = await tutor_with_student(tutor, student)
        url = "https://calendar.example/private/secret-token.ics"
        feeds.content[url] = feed(event("a", MONDAY, 8)).encode()
        await student.post("/api/schedule/sources/ics", json={"url": url})

        calendar = (
            await tutor.get("/api/schedule", params={"student_id": me["student"]["id"]})
        ).json()

        assert calendar["sources"][0]["ics_url"] is None

    async def test_a_tutors_calendar_is_private(self, make_client: ClientFactory) -> None:
        tutor, student = make_client(), make_client()
        await tutor_with_student(tutor, student)
        source = (await tutor.post("/api/schedule/sources/template", json=template())).json()

        response = await student.post(f"/api/schedule/sources/{source['id']}/sync")

        assert response.status_code == 404

    async def test_parent_keeps_the_timetable_of_a_child_without_account(
        self, make_client: ClientFactory
    ) -> None:
        parent, tutor = make_client(), make_client()
        await register(parent, "parent")
        child = (
            await parent.post(
                "/api/children",
                json={"full_name": "Маша", "birth_date": MINOR_BIRTH_DATE.isoformat()},
            )
        ).json()
        await register(tutor, "tutor")
        await accept(parent, await invite_student(tutor), student_id=child["id"])

        created = await parent.post(
            "/api/schedule/sources/template",
            params={"student_id": child["id"]},
            json=template(),
        )
        place = await parent.post(
            "/api/schedule/places", params={"student_id": child["id"]}, json={"name": "Школа"}
        )
        by_tutor = await tutor.post(
            "/api/schedule/sources/template",
            params={"student_id": child["id"]},
            json=template(),
        )

        assert created.status_code == 201, created.text
        assert place.status_code == 201
        assert by_tutor.status_code == 403
        calendar = (await parent.get("/api/schedule", params={"student_id": child["id"]})).json()
        assert calendar["student_id"] == child["id"]
        assert calendar["user_id"] is None
        assert set(calendar["allowed_actions"]) == {"calendar.view", "calendar.manage"}
        assert len(await busy(tutor, child["id"])) == 3

    async def test_stranger_does_not_see_a_students_calendar(
        self, make_client: ClientFactory
    ) -> None:
        tutor, student, stranger = make_client(), make_client(), make_client()
        me = await tutor_with_student(tutor, student)
        await register(stranger, "tutor")

        response = await stranger.get("/api/schedule", params={"student_id": me["student"]["id"]})

        assert response.status_code == 404


async def test_busy_range_is_limited(client: AsyncClient) -> None:
    await register(client, "tutor")

    too_long = await client.get(
        "/api/schedule/busy",
        params={"start": "2026-01-01T00:00:00Z", "end": "2026-12-01T00:00:00Z"},
    )
    naive = await client.get(
        "/api/schedule/busy", params={"start": "2026-01-01T00:00:00", "end": "2026-01-02T00:00:00"}
    )

    assert too_long.status_code == 422
    assert naive.status_code == 422


async def test_deleting_a_place_keeps_the_classes(client: AsyncClient) -> None:
    await register(client, "tutor")
    place = (await client.post("/api/schedule/places", json={"name": "Корпус 1"})).json()
    await client.post("/api/schedule/sources/template", json=template(default_place_id=place["id"]))
    assert {b["place_id"] for b in await busy(client)} == {place["id"]}

    response = await client.delete(f"/api/schedule/places/{place['id']}")

    assert response.status_code == 204
    assert {b["place_id"] for b in await busy(client)} == {None}


async def test_background_sync_keeps_old_blocks_when_the_feed_breaks(
    client: AsyncClient, feeds: FakeFeeds, session: AsyncSession
) -> None:
    await register(client, "tutor")
    url = "https://calendar.example/feed.ics"
    feeds.content[url] = feed(event("a", MONDAY, 8)).encode()
    await client.post("/api/schedule/sources/ics", json={"url": url})
    await client.post("/api/schedule/sources/template", json=template())
    source_id = await session.scalar(
        select(ScheduleSource.id).where(ScheduleSource.kind == "ics_url")
    )
    assert source_id is not None

    # Nothing is due right after the import; a feed is due after the sync interval,
    # a template only after a day.
    assert await due_source_ids(session) == []
    later = datetime.now(UTC) + timedelta(hours=7)
    assert await due_source_ids(session, later) == [source_id]
    assert len(await due_source_ids(session, later + timedelta(days=1))) == 2

    feeds.content[url] = IcsFetchError("timeout", "The calendar server did not answer in time")
    assert await sync_by_id(session, source_id) is None

    calendar = (await client.get("/api/schedule")).json()
    failed = next(s for s in calendar["sources"] if s["kind"] == "ics_url")
    assert failed["last_sync_error"] == "timeout"
    assert "Лекция" in [b["title"] for b in await busy(client)]
