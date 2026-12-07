"""Lessons: booking, confirming, moving and cancelling; no double bookings (ADR 0010)."""

import asyncio
from datetime import UTC, datetime, time, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Lesson
from tests.api.test_schedule import MONDAY
from tests.conftest import ClientFactory
from tests.helpers import register, tutor_with_student


def at(hour: int, days: int = 0) -> datetime:
    return datetime.combine(MONDAY + timedelta(days=days), time(hour), UTC)


async def linked(make_client: ClientFactory) -> tuple[AsyncClient, AsyncClient, str]:
    """A tutor and a student with a 60-minute online tutoring; returns its id."""
    tutor, student = make_client(), make_client()
    await tutor_with_student(tutor, student)
    [tutoring] = (await tutor.get("/api/tutor/students")).json()
    return tutor, student, tutoring["id"]


async def book(client: AsyncClient, tutoring_id: str, starts_at: datetime) -> Any:
    return await client.post(
        "/api/lessons", json={"tutoring_id": tutoring_id, "starts_at": starts_at.isoformat()}
    )


async def lessons_of(client: AsyncClient) -> list[dict[str, Any]]:
    response = await client.get(
        "/api/lessons",
        params={"start": at(0).isoformat(), "end": at(0, days=14).isoformat()},
    )
    assert response.status_code == 200, response.text
    found: list[dict[str, Any]] = response.json()
    return found


async def test_a_student_books_and_the_tutor_confirms(make_client: ClientFactory) -> None:
    tutor, student, tutoring_id = await linked(make_client)

    booked = await book(student, tutoring_id, at(10))
    [seen] = await lessons_of(tutor)
    confirmed = await tutor.post(f"/api/lessons/{seen['id']}/confirm")

    assert booked.status_code == 201, booked.text
    lesson = booked.json()
    assert lesson["status"] == "requested"
    assert lesson["ends_at"] == at(11).isoformat().replace("+00:00", "Z")
    assert lesson["subject"] == "Математика"
    assert lesson["allowed_actions"] == ["lesson.book"]
    assert seen["allowed_actions"] == ["lesson.book", "lesson.confirm"]
    assert confirmed.json()["status"] == "confirmed"
    assert [item["status"] for item in await lessons_of(student)] == ["confirmed"]


async def test_the_tutors_booking_and_auto_confirm_need_no_request(
    make_client: ClientFactory,
) -> None:
    tutor, student, tutoring_id = await linked(make_client)

    own = await book(tutor, tutoring_id, at(10))
    settings = await tutor.patch("/api/me", json={"auto_confirm": True, "late_cancel_hours": 12})
    auto = await book(student, tutoring_id, at(12))
    not_a_tutor = await student.patch("/api/me", json={"auto_confirm": True})

    assert own.json()["status"] == "confirmed"
    assert settings.json()["tutor"] == {
        "subjects": [],
        "auto_confirm": True,
        "late_cancel_hours": 12,
    }
    assert auto.json()["status"] == "confirmed"
    assert not_a_tutor.status_code == 403


async def test_two_bookings_of_one_slot_let_exactly_one_through(
    make_client: ClientFactory,
) -> None:
    tutor, student, tutoring_id = await linked(make_client)

    responses = await asyncio.gather(
        book(student, tutoring_id, at(10)), book(tutor, tutoring_id, at(10))
    )

    assert sorted(r.status_code for r in responses) == [201, 409]
    [refused] = [r for r in responses if r.status_code == 409]
    assert refused.json()["error"]["code"] in {"slot_taken", "slot_unavailable"}
    assert len(await lessons_of(tutor)) == 1


async def test_the_database_refuses_overlapping_lessons(
    make_client: ClientFactory, session: AsyncSession
) -> None:
    tutor, _, tutoring_id = await linked(make_client)
    lesson = (await book(tutor, tutoring_id, at(10))).json()
    row = await session.get(Lesson, lesson["id"])
    assert row is not None

    session.add(
        Lesson(
            tutoring_id=row.tutoring_id,
            tutor_id=row.tutor_id,
            student_id=row.student_id,
            starts_at=at(10) + timedelta(minutes=30),
            ends_at=at(11) + timedelta(minutes=30),
            lesson_format=row.lesson_format,
            status=row.status,
            price_kopecks=row.price_kopecks,
        )
    )

    with pytest.raises(IntegrityError, match="ex_lessons_tutor_overlap"):
        await session.commit()


async def test_booked_time_is_no_longer_offered(make_client: ClientFactory) -> None:
    tutor, student, tutoring_id = await linked(make_client)
    await book(tutor, tutoring_id, at(10))

    again = await book(student, tutoring_id, at(10) + timedelta(minutes=30))
    response = await student.get(
        f"/api/lessons/slots/{tutoring_id}",
        params={"start": at(9).isoformat(), "end": at(13).isoformat(), "step_minutes": 60},
    )
    assert response.status_code == 200, response.text
    slots = response.json()

    assert again.status_code == 409
    assert again.json()["error"]["code"] == "slot_unavailable"
    starts = {datetime.fromisoformat(slot["start"]) for slot in slots["slots"]}
    assert at(10) not in starts
    assert at(11) in starts


async def test_the_student_sees_the_tutor_busy_without_titles(
    make_client: ClientFactory,
) -> None:
    tutor, student, tutoring_id = await linked(make_client)
    await tutor.post(
        "/api/schedule/blocks",
        json={"title": "Встреча", "starts_at": at(10).isoformat(), "ends_at": at(11).isoformat()},
    )

    params = {"start": at(9).isoformat(), "end": at(13).isoformat()}
    seen = (await student.get(f"/api/lessons/slots/{tutoring_id}", params=params)).json()
    own = (await tutor.get(f"/api/lessons/slots/{tutoring_id}", params=params)).json()

    partner = [z for z in seen["zones"] if z["reason"]["side"] == "partner"]
    assert partner, "the tutor's busy hour reaches the student"
    assert all(zone["reason"]["title"] is None for zone in partner)
    assert "Встреча" in [zone["reason"]["title"] for zone in own["zones"]]


async def test_moved_by_the_student_a_lesson_waits_for_the_tutor_again(
    make_client: ClientFactory,
) -> None:
    tutor, student, tutoring_id = await linked(make_client)
    lesson = (await book(tutor, tutoring_id, at(10))).json()

    moved = await student.post(
        f"/api/lessons/{lesson['id']}/reschedule",
        json={"starts_at": at(15, days=1).isoformat()},
    )

    assert moved.status_code == 200, moved.text
    assert moved.json()["status"] == "requested"
    assert datetime.fromisoformat(moved.json()["starts_at"]) == at(15, days=1)


async def test_a_late_cancellation_is_marked(make_client: ClientFactory) -> None:
    tutor, student, tutoring_id = await linked(make_client)
    soon = datetime.now(UTC).replace(microsecond=0) + timedelta(hours=2)
    early = (await book(tutor, tutoring_id, at(10, days=7))).json()
    late = (await book(tutor, tutoring_id, soon)).json()

    on_time = await student.post(f"/api/lessons/{early['id']}/cancel", json={})
    too_late = await student.post(f"/api/lessons/{late['id']}/cancel", json={"reason": "Заболел"})
    again = await tutor.post(f"/api/lessons/{late['id']}/cancel", json={})

    assert on_time.json()["late_cancellation"] is False
    assert too_late.json()["late_cancellation"] is True
    assert too_late.json()["cancel_reason"] == "Заболел"
    assert too_late.json()["allowed_actions"] == []
    assert again.status_code == 409


async def test_strangers_and_the_past_are_refused(make_client: ClientFactory) -> None:
    tutor, student, tutoring_id = await linked(make_client)
    stranger = make_client()
    await register(stranger, "tutor")
    lesson = (await book(tutor, tutoring_id, at(10))).json()

    foreign = await book(stranger, tutoring_id, at(12))
    foreign_cancel = await stranger.post(f"/api/lessons/{lesson['id']}/cancel", json={})
    past = await book(student, tutoring_id, datetime.now(UTC) - timedelta(days=1))
    student_confirm = await student.post(f"/api/lessons/{lesson['id']}/confirm")

    assert foreign.status_code == 404
    assert foreign_cancel.status_code == 404
    assert past.status_code == 422
    assert student_confirm.status_code in {403, 409}
    assert await lessons_of(stranger) == []


async def test_weekly_lessons_leave_out_a_busy_week(make_client: ClientFactory) -> None:
    tutor, student, tutoring_id = await linked(make_client)
    await tutor.post(
        "/api/schedule/blocks",
        json={
            "title": "Конференция",
            "starts_at": at(9, days=14).isoformat(),
            "ends_at": at(12, days=14).isoformat(),
        },
    )

    response = await student.post(
        "/api/lessons/series",
        json={"tutoring_id": tutoring_id, "starts_at": at(10).isoformat(), "weeks": 4},
    )

    assert response.status_code == 201, response.text
    result = response.json()
    starts = [datetime.fromisoformat(item["starts_at"]) for item in result["booked"]]
    assert starts == [at(10), at(10, days=7), at(10, days=21)]
    assert {item["series_id"] for item in result["booked"]} == {result["series_id"]}
    assert [datetime.fromisoformat(item["starts_at"]) for item in result["skipped"]] == [
        at(10, days=14)
    ]
    assert result["skipped"][0]["code"] == "slot_unavailable"


async def test_the_rest_of_a_series_is_cancelled_at_once(make_client: ClientFactory) -> None:
    tutor, student, tutoring_id = await linked(make_client)
    result = (
        await tutor.post(
            "/api/lessons/series",
            json={"tutoring_id": tutoring_id, "starts_at": at(10).isoformat(), "weeks": 3},
        )
    ).json()

    cancelled = await student.post(
        f"/api/lessons/series/{result['series_id']}/cancel", json={"reason": "Каникулы"}
    )
    none_free = await tutor.post(
        "/api/lessons/series",
        json={"tutoring_id": tutoring_id, "starts_at": at(10).isoformat(), "weeks": 2},
    )

    assert cancelled.status_code == 200, cancelled.text
    assert [item["status"] for item in cancelled.json()] == ["cancelled"] * 3
    assert none_free.status_code == 201  # the cancelled weeks are free again
    assert len(none_free.json()["booked"]) == 2
    again = await tutor.post(
        "/api/lessons/series",
        json={"tutoring_id": tutoring_id, "starts_at": at(10).isoformat(), "weeks": 2},
    )
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "series_unavailable"


async def test_busy_time_added_over_a_lesson_is_a_conflict(make_client: ClientFactory) -> None:
    tutor, student, tutoring_id = await linked(make_client)
    await book(tutor, tutoring_id, at(10))
    await book(tutor, tutoring_id, at(14))
    await book(tutor, tutoring_id, at(17))

    await student.post(
        "/api/schedule/blocks",
        json={
            "title": "Пару перенесли",
            "starts_at": (at(10) + timedelta(minutes=30)).isoformat(),
            "ends_at": (at(11) + timedelta(minutes=30)).isoformat(),
        },
    )
    await tutor.post(
        "/api/schedule/blocks",
        json={"title": "Врач", "starts_at": at(17).isoformat(), "ends_at": at(18).isoformat()},
    )

    assert [item["conflict"] for item in await lessons_of(tutor)] == [True, False, True]
    assert [item["conflict"] for item in await lessons_of(student)] == [True, False, True]
