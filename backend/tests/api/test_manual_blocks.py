"""Busy time typed in by hand: «к врачу во вторник», a trip, a holiday."""

from datetime import UTC, datetime, time, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.schedule_sync import due_source_ids
from tests.api.test_schedule import MONDAY, busy, template
from tests.conftest import ClientFactory
from tests.helpers import register, tutor_with_student


def moment(hour: int, days: int = 0) -> datetime:
    return datetime.combine(MONDAY + timedelta(days=days), time(hour), UTC)


def at(hour: int, days: int = 0) -> str:
    return moment(hour, days).isoformat()


def block(**overrides: Any) -> dict[str, Any]:
    return {"title": "Стоматолог", "starts_at": at(10), "ends_at": at(12), **overrides}


async def test_a_block_typed_in_by_hand_is_busy_time(client: AsyncClient) -> None:
    await register(client, "tutor")

    first = await client.post("/api/schedule/blocks", json=block())
    second = await client.post(
        "/api/schedule/blocks", json=block(title="", starts_at=at(15), ends_at=at(9, days=3))
    )
    calendar = (await client.get("/api/schedule")).json()

    assert first.status_code == 201, first.text
    assert [b["title"] for b in await busy(client)] == ["Стоматолог", "Занят"]
    # Both live in the calendar's one hand-made source.
    manual = [s for s in calendar["sources"] if s["kind"] == "manual"]
    assert len(manual) == 1
    assert first.json()["source_id"] == second.json()["source_id"] == manual[0]["id"]


async def test_a_block_closes_free_time(client: AsyncClient) -> None:
    await register(client, "tutor")
    await client.post("/api/schedule/blocks", json=block())

    response = await client.post(
        "/api/schedule/availability",
        json={"start": at(9), "end": at(13), "duration_minutes": 60},
    )

    assert response.status_code == 200, response.text
    free = [
        (datetime.fromisoformat(i["start"]), datetime.fromisoformat(i["end"]))
        for i in response.json()["free"]
    ]
    assert free, "the hours around the block stay free"
    assert all(end <= moment(10) or start >= moment(12) for start, end in free)


async def test_a_block_is_removed_but_an_imported_class_is_not(client: AsyncClient) -> None:
    await register(client, "tutor")
    created = (await client.post("/api/schedule/blocks", json=block())).json()
    await client.post("/api/schedule/sources/template", json=template())
    imported = next(b for b in await busy(client) if b["title"] == "Матанализ")

    removed = await client.delete(f"/api/schedule/blocks/{created['id']}")
    refused = await client.delete(f"/api/schedule/blocks/{imported['id']}")

    assert removed.status_code == 204
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "not_a_manual_block"
    assert "Стоматолог" not in [b["title"] for b in await busy(client)]


async def test_a_block_needs_a_time_zone_and_an_end_after_its_start(
    client: AsyncClient,
) -> None:
    await register(client, "tutor")

    backwards = await client.post("/api/schedule/blocks", json=block(ends_at=at(9)))
    naive = await client.post(
        "/api/schedule/blocks",
        json=block(starts_at="2026-12-07T10:00:00", ends_at="2026-12-07T12:00:00"),
    )
    too_long = await client.post("/api/schedule/blocks", json=block(ends_at=at(10, days=100)))

    assert [backwards.status_code, naive.status_code, too_long.status_code] == [422, 422, 422]


async def test_a_tutor_cannot_add_busy_time_to_a_students_calendar(
    make_client: ClientFactory,
) -> None:
    tutor, student = make_client(), make_client()
    me = await tutor_with_student(tutor, student)
    student_id = me["student"]["id"]
    created = (await student.post("/api/schedule/blocks", json=block())).json()

    added = await tutor.post(
        "/api/schedule/blocks", params={"student_id": student_id}, json=block()
    )
    removed = await tutor.delete(f"/api/schedule/blocks/{created['id']}")

    assert added.status_code == 403
    assert removed.status_code == 403
    assert [b["title"] for b in await busy(tutor, student_id)] == ["Стоматолог"]


async def test_background_sync_leaves_blocks_typed_in_by_hand_alone(
    client: AsyncClient, session: AsyncSession
) -> None:
    await register(client, "tutor")
    await client.post("/api/schedule/blocks", json=block())

    assert await due_source_ids(session) == []
