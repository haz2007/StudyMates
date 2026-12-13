"""Scheduling rules and free slots through the API: who edits, what the engine returns."""

from datetime import UTC, datetime, time, timedelta
from typing import Any

from httpx import AsyncClient

from tests.conftest import ClientFactory
from tests.helpers import MINOR_BIRTH_DATE, accept, invite_student, register, tutor_with_student

TODAY = datetime.now(UTC).date()
# Next Monday: the past is closed for lessons, so the tests look ahead.
MONDAY = TODAY - timedelta(days=TODAY.weekday()) + timedelta(weeks=1)


def at(hour: int, minute: int = 0, days: int = 0) -> str:
    """A moment on that Monday (plus days), in UTC."""
    moment = datetime.combine(MONDAY + timedelta(days=days), time(hour, minute), UTC)
    return moment.isoformat().replace("+00:00", "Z")


WORKING_HOURS = {
    "kind": "working_hours",
    "windows": [{"weekday": 0, "start": "10:00", "end": "20:00"}],
}
MONDAY_RANGE = {"start": at(0), "end": at(0, days=1)}


def classes(start: str = "09:00", end: str = "10:30") -> dict[str, Any]:
    """A Monday class in Moscow; term around the test week."""
    return {
        "name": "Пары",
        "timezone": "Europe/Moscow",
        "term_start": (MONDAY - timedelta(weeks=1)).isoformat(),
        "term_end": (MONDAY + timedelta(weeks=4)).isoformat(),
        "entries": [{"weekday": 0, "starts_at": start, "ends_at": end, "title": "Матанализ"}],
    }


async def put_rules(client: AsyncClient, rules: list[dict[str, Any]], **params: str) -> Any:
    response = await client.put("/api/schedule/rules", params=params, json={"rules": rules})
    assert response.status_code == 200, response.text
    return response.json()


async def availability(client: AsyncClient, **body: Any) -> dict[str, Any]:
    params = {"student_id": body.pop("student_id")} if "student_id" in body else {}
    response = await client.post(
        "/api/schedule/availability", params=params, json={**MONDAY_RANGE, **body}
    )
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


def closed_by(result: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [zone for zone in result["zones"] if zone["reason"]["kind"] == kind]


def starts(result: dict[str, Any]) -> list[str]:
    return [slot["start"] for slot in result["slots"]]


class TestRules:
    async def test_rules_are_kept_in_order_with_stable_ids(self, client: AsyncClient) -> None:
        await register(client, "tutor")
        limit = {"kind": "daily_limit", "max_lessons": 4}
        saved = await put_rules(client, [WORKING_HOURS, limit])
        assert [rule["kind"] for rule in saved] == ["working_hours", "daily_limit"]
        assert saved[0]["hard"] is True

        # Keep the limit (now soft and first), drop the working hours, add a break.
        changed = {**saved[1], "hard": False, "weight": 3}
        again = await put_rules(client, [changed, {"kind": "min_break", "minutes": 15}])

        assert [rule["kind"] for rule in again] == ["daily_limit", "min_break"]
        assert again[0]["id"] == saved[1]["id"]
        assert again[0]["weight"] == 3
        calendar = (await client.get("/api/schedule")).json()
        assert calendar["rules"] == again

    async def test_invalid_rules_are_rejected(self, client: AsyncClient) -> None:
        await register(client, "tutor")
        bad = [
            {
                "kind": "working_hours",
                "windows": [{"weekday": 0, "start": "20:00", "end": "10:00"}],
            },
            {"kind": "buffer", "minutes": 1000},
            {"kind": "teleport"},
            {"kind": "days_off", "dates": [{"start": "2027-01-08", "end": "2027-01-01"}]},
        ]
        for rule in bad:
            response = await client.put("/api/schedule/rules", json={"rules": [rule]})
            assert response.status_code == 422, rule
        too_many = [{"kind": "min_break", "minutes": 10}] * 21
        response = await client.put("/api/schedule/rules", json={"rules": too_many})
        assert response.status_code == 422

    async def test_buffer_may_name_only_own_places(self, make_client: ClientFactory) -> None:
        mine, other = make_client(), make_client()
        await register(mine, "student")
        await register(other, "student")
        own = (await mine.post("/api/schedule/places", json={"name": "Корпус"})).json()
        foreign = (await other.post("/api/schedule/places", json={"name": "Дом"})).json()

        ok = await put_rules(
            mine,
            [{"kind": "buffer", "minutes": 15, "places": [{"place_id": own["id"], "minutes": 60}]}],
        )
        assert ok[0]["places"] == [{"place_id": own["id"], "minutes": 60}]
        response = await mine.put(
            "/api/schedule/rules",
            json={
                "rules": [
                    {
                        "kind": "travel",
                        "minutes": 15,
                        "places": [{"place_id": foreign["id"], "minutes": 5}],
                    }
                ]
            },
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "place_not_found"

    async def test_tutor_sees_but_does_not_change_student_rules(
        self, make_client: ClientFactory
    ) -> None:
        tutor, student = make_client(), make_client()
        me = await tutor_with_student(tutor, student)
        await put_rules(student, [{"kind": "buffer", "minutes": 30}])
        student_id = me["student"]["id"]

        calendar = (await tutor.get("/api/schedule", params={"student_id": student_id})).json()
        assert [rule["kind"] for rule in calendar["rules"]] == ["buffer"]
        response = await tutor.put(
            "/api/schedule/rules", params={"student_id": student_id}, json={"rules": []}
        )
        assert response.status_code == 403

    async def test_parent_sets_rules_of_a_child_who_lives_in_their_time_zone(
        self, make_client: ClientFactory
    ) -> None:
        parent, tutor = make_client(), make_client()
        await register(parent, "parent")
        await parent.patch("/api/me", json={"timezone": "Asia/Novosibirsk"})
        child = (
            await parent.post(
                "/api/children",
                json={"full_name": "Маша", "birth_date": MINOR_BIRTH_DATE.isoformat()},
            )
        ).json()
        await register(tutor, "tutor")
        await accept(parent, await invite_student(tutor), student_id=child["id"])

        await put_rules(parent, [{"kind": "days_off", "weekdays": [6]}], student_id=child["id"])

        # The tutor lives in Moscow, but the child's days are Novosibirsk days.
        calendar = (await tutor.get("/api/schedule", params={"student_id": child["id"]})).json()
        assert calendar["timezone"] == "Asia/Novosibirsk"
        assert calendar["rules"][0]["weekdays"] == [6]


class TestAvailability:
    async def test_free_time_by_saved_and_by_unsaved_rules(self, client: AsyncClient) -> None:
        await register(client, "tutor")
        await client.post("/api/schedule/sources/template", json=classes())
        await put_rules(client, [WORKING_HOURS])

        saved = await availability(client)
        # Moscow 10:00-20:00 is 07:00-17:00 UTC; the class ends at 10:30 (07:30 UTC).
        assert saved["free"] == [{"start": at(7, 30), "end": at(17)}]
        assert starts(saved)[:2] == [at(7, 30), at(8)]
        assert saved["timezone"] == "Europe/Moscow"
        kinds = {zone["reason"]["kind"] for zone in saved["zones"]}
        assert kinds == {"busy", "working_hours"}

        # Unsaved: a buffer after classes and a soft wish to stop by 18:00.
        draft = [
            WORKING_HOURS,
            {"kind": "buffer", "minutes": 30},
            {
                "kind": "working_hours",
                "hard": False,
                "weight": 4,
                "windows": [{"weekday": 0, "start": "10:00", "end": "18:00"}],
            },
        ]
        preview = await availability(client, rules=draft, duration_minutes=90, step_minutes=60)
        assert preview["free"] == [{"start": at(8), "end": at(17)}]
        assert preview["duration_minutes"] == 90
        late = next(slot for slot in preview["slots"] if slot["start"] == at(15))
        assert late["penalty"] == 4
        assert late["reasons"][0]["rule_index"] == 2
        # Nothing was saved by the preview.
        assert len((await client.get("/api/schedule")).json()["rules"]) == 1

    async def test_explains_why_a_time_is_closed(self, client: AsyncClient) -> None:
        await register(client, "tutor")
        await client.post("/api/schedule/sources/template", json=classes())
        await put_rules(client, [WORKING_HOURS, {"kind": "buffer", "minutes": 30}])

        result = await availability(client, explain_at=at(7))

        explanation = result["explanation"]
        assert explanation["available"] is False
        assert [(r["kind"], r["title"], r["rule_index"]) for r in explanation["reasons"]] == [
            ("busy", "Матанализ", None),
            ("buffer", "Матанализ", 1),
        ]
        assert explanation["start"] == at(7)
        assert explanation["end"] == at(8)

    async def test_travel_follows_how_the_class_is_held(self, client: AsyncClient) -> None:
        await register(client, "tutor")
        body = classes()
        body["entries"].append(
            {
                "weekday": 0,
                "starts_at": "13:00",
                "ends_at": "14:00",
                "title": "Вебинар",
                "online": True,
            }
        )
        await client.post("/api/schedule/sources/template", json=body)
        travel = {"kind": "travel", "minutes": 60}
        [saved] = await put_rules(client, [travel])
        assert saved["classes"] == "any"

        # An online lesson: travel after the in-person class only (09:00-10:30 Moscow).
        online = await availability(client)
        assert {(r["start"], r["end"]) for r in closed_by(online, "travel")} == {
            (at(5), at(6)),
            (at(7, 30), at(8, 30)),
        }
        # An in-person lesson: around the webinar too.
        offline = await availability(client, format="offline")
        assert len(closed_by(offline, "travel")) == 4
        # Only after in-person classes, even for an in-person lesson.
        rules = [{**travel, "classes": "offline"}]
        narrowed = await availability(client, format="offline", rules=rules)
        assert len(closed_by(narrowed, "travel")) == 2

    async def test_range_is_validated(self, client: AsyncClient) -> None:
        await register(client, "tutor")
        bad = [
            {"start": at(0), "end": at(0)},
            {"start": at(0), "end": at(0, days=40)},
            {**MONDAY_RANGE, "explain_at": at(0, days=2)},
            {**MONDAY_RANGE, "step_minutes": 20},
            {**MONDAY_RANGE, "duration_minutes": 5},
        ]
        for body in bad:
            response = await client.post("/api/schedule/availability", json=body)
            assert response.status_code == 422, body


class TestTutoringSlots:
    async def test_slots_suit_both_tutor_and_student(self, make_client: ClientFactory) -> None:
        tutor, student = make_client(), make_client()
        await tutor_with_student(tutor, student)
        await put_rules(tutor, [WORKING_HOURS])
        await student.post("/api/schedule/sources/template", json=classes())
        await put_rules(student, [{"kind": "buffer", "minutes": 30}])
        tutoring = (await tutor.get("/api/tutor/students")).json()[0]

        response = await tutor.get(
            f"/api/tutor/students/{tutoring['id']}/slots", params=MONDAY_RANGE
        )

        assert response.status_code == 200, response.text
        result = response.json()
        # The tutoring's own terms: 60 minutes online.
        assert (result["duration_minutes"], result["format"]) == (60, "online")
        # The student's class ends at 07:30 UTC plus 30 minutes to get home.
        assert result["free"] == [{"start": at(8), "end": at(17)}]
        assert starts(result)[0] == at(8)
        assert starts(result)[-1] == at(16)
        sides = {(zone["reason"]["side"], zone["reason"]["kind"]) for zone in result["zones"]}
        assert sides == {("own", "working_hours"), ("partner", "busy"), ("partner", "buffer")}

        # The same picture from the rules editor with the student chosen.
        preview = await availability(tutor, tutoring_id=tutoring["id"], duration_minutes=60)
        assert preview["free"] == result["free"]
        assert starts(preview) == starts(result)

    async def test_duration_and_format_can_be_overridden(self, make_client: ClientFactory) -> None:
        tutor, student = make_client(), make_client()
        await tutor_with_student(tutor, student)
        await student.post("/api/schedule/sources/template", json=classes())
        await put_rules(student, [{"kind": "travel", "minutes": 45}])
        tutoring = (await tutor.get("/api/tutor/students")).json()[0]

        result = (
            await tutor.get(
                f"/api/tutor/students/{tutoring['id']}/slots",
                params={**MONDAY_RANGE, "duration_minutes": 90, "format": "offline"},
            )
        ).json()

        assert (result["duration_minutes"], result["format"]) == (90, "offline")
        travel = [z for z in result["zones"] if z["reason"]["kind"] == "travel"]
        assert [(z["start"], z["end"]) for z in travel] == [
            (at(5, 15), at(6)),
            (at(7, 30), at(8, 15)),
        ]

    async def test_only_the_tutor_searches_slots(self, make_client: ClientFactory) -> None:
        tutor, student, other = make_client(), make_client(), make_client()
        await tutor_with_student(tutor, student)
        await register(other, "tutor")
        tutoring = (await tutor.get("/api/tutor/students")).json()[0]
        url = f"/api/tutor/students/{tutoring['id']}/slots"

        assert (await student.get(url, params=MONDAY_RANGE)).status_code == 403
        assert (await other.get(url, params=MONDAY_RANGE)).status_code == 404
        response = await other.post(
            "/api/schedule/availability", json={**MONDAY_RANGE, "tutoring_id": tutoring["id"]}
        )
        assert response.status_code == 404

    async def test_student_side_only_on_your_own_calendar(self, make_client: ClientFactory) -> None:
        tutor, student = make_client(), make_client()
        me = await tutor_with_student(tutor, student)
        tutoring = (await tutor.get("/api/tutor/students")).json()[0]

        response = await tutor.post(
            "/api/schedule/availability",
            params={"student_id": me["student"]["id"]},
            json={**MONDAY_RANGE, "tutoring_id": tutoring["id"]},
        )

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "own_calendar_only"


async def test_tutor_registration_saves_working_hours(client: AsyncClient) -> None:
    created = await client.post(
        "/api/auth/register",
        json={
            "email": "working-hours@example.com",
            "password": "valid long password",
            "full_name": "Test Tutor",
            "role": "tutor",
            "working_hours": [{"weekday": 0, "start": "11:00", "end": "19:00"}],
        },
    )
    assert created.status_code == 201, created.text
    result = await client.get("/api/schedule")
    assert result.status_code == 200
    [rule] = result.json()["rules"]
    assert rule["kind"] == "working_hours"
    assert rule["hard"] is True
    assert rule["windows"] == [{"weekday": 0, "start": "11:00:00", "end": "19:00:00"}]
