from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Lesson
from app.models.base import utcnow
from tests.api.test_lessons import at, book, linked
from tests.conftest import ClientFactory
from tests.helpers import accept, invite_guardian, register


async def test_lesson_topics_notes_and_feedback(
    make_client: ClientFactory, session: AsyncSession
) -> None:
    tutor, student, tutoring = await linked(make_client)
    lesson = (await book(tutor, tutoring, at(10))).json()
    path = f"/api/lessons/{lesson['id']}/study"
    feedback = {"kind": "feedback", "text": "Good explanation"}
    assert (await student.post(path, json=feedback)).status_code == 403
    assert (await student.post(path, json={"kind": "note", "text": "Note"})).status_code == 403

    topic = await student.post(path, json={"kind": "topic", "text": "Quadratic functions"})
    assert topic.status_code == 201, topic.text
    resolve = f"{path}/{topic.json()['id']}/resolve"
    assert (await student.post(resolve)).status_code == 403
    closed = await tutor.post(resolve)
    assert closed.json()["resolved_at"] is not None
    assert (await tutor.post(resolve)).json()["resolved_at"] == closed.json()["resolved_at"]

    row = await session.get(Lesson, lesson["id"])
    assert row is not None
    row.starts_at = utcnow() - timedelta(hours=2)
    row.ends_at = row.starts_at + timedelta(hours=1)
    await session.commit()
    assert (await student.post(path, json=feedback)).status_code == 201
    assert (
        await tutor.post(path, json={"kind": "note", "text": "Practice graphs"})
    ).status_code == 201
    entries = (await student.get(path)).json()["entries"]
    assert {item["kind"] for item in entries} == {"topic", "note", "feedback"}


async def test_parent_permissions_filter_lesson_records(make_client: ClientFactory) -> None:
    tutor, student, tutoring = await linked(make_client)
    lesson = (await book(tutor, tutoring, at(10))).json()
    path = f"/api/lessons/{lesson['id']}/study"
    parent = make_client()
    await register(parent, "parent")
    token = await invite_guardian(
        tutor,
        lesson["student_id"],
        permissions={"schedule": True, "homework": True, "finance": False, "feedback": False},
    )
    accepted = await accept(parent, token)
    assert (await parent.get(path)).status_code == 404
    link_path = f"/api/guardian-links/{accepted['guardian_link_id']}/consent"
    consent = await student.post(link_path)
    assert consent.status_code == 204, consent.text
    assert (
        await tutor.post(path, json={"kind": "note", "text": "Practice graphs"})
    ).status_code == 201
    assert (await parent.get(path)).json()["entries"] == []
    topic = await parent.post(path, json={"kind": "topic", "text": "Help with graphs"})
    assert topic.status_code == 201, topic.text
    assert topic.json()["by_parent"] is True
