import asyncio
from datetime import timedelta
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Lesson
from app.models.base import utcnow
from tests.api.test_lessons import at, book, linked
from tests.conftest import ClientFactory
from tests.helpers import accept, invite_guardian, register


async def test_explicit_charge_partial_payments_and_access(
    make_client: ClientFactory, session: AsyncSession
) -> None:
    tutor, student, tutoring = await linked(make_client)
    parent = make_client()
    await register(parent, "parent")
    lesson = (await book(tutor, tutoring, at(10))).json()
    lesson_id = lesson["id"]
    student_id = lesson["student_id"]
    amount = lesson["price_kopecks"]
    await accept(
        parent,
        await invite_guardian(
            student,
            student_id,
            permissions={"schedule": True, "homework": True, "finance": False, "feedback": True},
        ),
    )
    path = f"/api/payments/charges/{lesson_id}"
    assert (await tutor.put(path, json={})).status_code == 409
    assert (await student.put(path, json={})).status_code == 404
    assert (await parent.get("/api/payments", params={"student_id": student_id})).status_code == 403
    row = await session.get(Lesson, lesson_id)
    assert row is not None
    row.starts_at = utcnow() - timedelta(days=2)
    row.ends_at = row.starts_at + timedelta(hours=1)
    await session.commit()
    assert (await tutor.get("/api/payments")).json() == []
    charge = {"due_on": (utcnow().date() - timedelta(days=1)).isoformat()}
    assert (await tutor.put(path, json=charge)).status_code == 204
    assert (await tutor.put(path, json=charge)).status_code == 204
    [seen] = (await student.get("/api/payments")).json()
    assert seen["remaining_kopecks"] == amount
    assert seen["overdue"] is True
    assert seen["can_record_payment"] is False

    first = {"id": str(uuid4()), "amount_kopecks": amount // 2}
    assert (await student.post(f"{path}/payments", json=first)).status_code == 404
    assert (await tutor.post(f"{path}/payments", json=first)).status_code == 204
    assert (await tutor.post(f"{path}/payments", json=first)).status_code == 204
    [seen] = (await tutor.get("/api/payments")).json()
    assert seen["paid_kopecks"] == amount // 2
    remaining = amount - seen["paid_kopecks"]

    results = await asyncio.gather(
        *(
            tutor.post(f"{path}/payments", json={"id": str(uuid4()), "amount_kopecks": remaining})
            for _ in range(2)
        )
    )
    assert sorted(result.status_code for result in results) == [204, 409]
    [seen] = (await tutor.get("/api/payments")).json()
    assert seen["paid_kopecks"] == seen["amount_kopecks"] == amount
    assert seen["remaining_kopecks"] == 0
    assert seen["overdue"] is False
