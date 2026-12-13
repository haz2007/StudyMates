import asyncio
from base64 import b64decode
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


async def test_parent_reports_and_tutor_confirms_transfer_once(
    make_client: ClientFactory, session: AsyncSession
) -> None:
    tutor, student, tutoring = await linked(make_client)
    parent = make_client()
    await register(parent, "parent")
    lesson = (await book(tutor, tutoring, at(10))).json()
    lesson_id, student_id = lesson["id"], lesson["student_id"]
    await accept(parent, await invite_guardian(student, student_id))
    row = await session.get(Lesson, lesson_id)
    assert row is not None
    row.starts_at = utcnow() - timedelta(days=2)
    row.ends_at = row.starts_at + timedelta(hours=1)
    await session.commit()

    settings = "/api/payments/transfer-settings"
    url = "https://bank.example/transfer"
    assert (await parent.put(settings, json={"url": url})).status_code == 403
    assert (
        await tutor.put(settings, json={"url": "http://bank.example/transfer"})
    ).status_code == 422
    assert (await tutor.put(settings, json={"url": url})).status_code == 200
    base = f"/api/payments/charges/{lesson_id}"
    assert (await tutor.put(base, json={})).status_code == 204
    query = {"student_id": student_id}
    [initial] = (await parent.get("/api/payments", params=query)).json()
    assert initial["payment_url"] == url
    details = {"url": url, "phone": "+79000000000", "bank": "Test Bank"}
    assert (await tutor.put(settings, json=details)).json() == details
    [with_details] = (await parent.get("/api/payments", params=query)).json()
    assert with_details["payment_phone"] == details["phone"]
    assert with_details["payment_bank"] == details["bank"]
    assert (await parent.get(settings)).status_code == 403

    amount = lesson["price_kopecks"] // 2
    invalid_report = {"amount_kopecks": amount, "screenshot": "PGh0bWw+"}
    assert (await parent.post(f"{base}/reports", json=invalid_report)).status_code == 422
    screenshot = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
        "/x8AAwMCAO+jf5cAAAAASUVORK5CYII="
    )
    body = {"amount_kopecks": amount, "screenshot": screenshot}
    responses = await asyncio.gather(
        parent.post(f"{base}/reports", json=body), parent.post(f"{base}/reports", json=body)
    )
    assert sorted(response.status_code for response in responses) == [204, 409]
    [pending] = (await tutor.get("/api/payments")).json()
    assert pending["remaining_kopecks"] == lesson["price_kopecks"]
    report_id = pending["pending_report"]["id"]
    review = f"{base}/reports/{report_id}"
    assert pending["pending_report"]["has_screenshot"] is True
    receipt = await tutor.get(f"{review}/screenshot")
    assert receipt.content == b64decode(screenshot)
    assert receipt.headers["content-disposition"] == 'attachment; filename="receipt.png"'
    stranger = make_client()
    await register(stranger, "tutor")
    assert (await stranger.get(f"{review}/screenshot")).status_code == 404
    assert (await parent.put(review, json={"approved": True})).status_code == 404
    assert (await tutor.put(review, json={"approved": True})).status_code == 204
    assert (await tutor.put(review, json={"approved": True})).status_code == 204
    [confirmed] = (await parent.get("/api/payments", params=query)).json()
    assert confirmed["paid_kopecks"] == amount
    assert confirmed["pending_report"] is None

    assert (await parent.post(f"{base}/reports", json=body)).status_code == 204
    [pending] = (await tutor.get("/api/payments")).json()
    report_id = pending["pending_report"]["id"]
    assert (
        await tutor.put(f"{base}/reports/{report_id}", json={"approved": False})
    ).status_code == 204
    [rejected] = (await parent.get("/api/payments", params=query)).json()
    assert rejected["paid_kopecks"] == amount
    assert rejected["pending_report"] is None
