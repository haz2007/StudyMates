from uuid import uuid4

from tests.api.test_lessons import at, book, linked
from tests.conftest import ClientFactory
from tests.helpers import register


async def test_online_meeting_link_is_private_until_confirmation(
    make_client: ClientFactory,
) -> None:
    tutor, student, tutoring = await linked(make_client)
    stranger = make_client()
    await register(stranger, "tutor")

    response = await book(student, tutoring, at(10))
    assert response.status_code == 201, response.text
    lesson_id = response.json()["id"]
    path = f"/api/lessons/{lesson_id}"
    url = "https://meet.example/room"
    assert (await stranger.get(path)).status_code == 404
    assert (await student.put(f"{path}/meeting", json={"url": url})).status_code == 404
    assert (
        await tutor.put(f"{path}/meeting", json={"url": "http://meet.example/room"})
    ).status_code == 422
    assert (await tutor.put(f"{path}/meeting", json={"url": url})).json()["meeting_url"] == url
    assert (await student.get(path)).json()["meeting_url"] is None
    assert (await tutor.post(f"{path}/confirm")).status_code == 200
    assert (await student.get(path)).json()["meeting_url"] == url
    assert (await tutor.put(f"{path}/meeting", json={"url": None})).json()["meeting_url"] is None


async def test_linked_assignments_appear_in_the_assigned_tutors_review_queue(
    make_client: ClientFactory,
) -> None:
    tutor, student, tutoring = await linked(make_client)
    lesson = (await book(tutor, tutoring, at(10))).json()
    path = f"/api/students/{lesson['student_id']}/homework"
    body = {"tutoring_id": tutoring, "instructions": "Practice graphs", "lesson_id": str(uuid4())}
    assert (await tutor.post(path, json=body)).status_code == 404
    body["lesson_id"] = lesson["id"]
    assigned = await tutor.post(path, json=body)
    assert assigned.status_code == 201, assigned.text
    assert assigned.json()["lesson_id"] == lesson["id"]

    work = f"{path}/{assigned.json()['id']}"
    queue = "/api/homework/review-queue"
    assert (await tutor.get(queue)).json() == []
    assert (await student.post(f"{work}/submit", json={"text": "Graph"})).status_code == 200
    [item] = (await tutor.get(queue)).json()
    assert item["id"] == assigned.json()["id"]
    assert (await student.get(queue)).json() == []
    review = {"accepted": False, "text": "Check the axes"}
    assert (await tutor.post(f"{work}/review", json=review)).status_code == 200
    assert (await tutor.get(queue)).json() == []
    assert (
        await student.post(f"{work}/submit", json={"text": "Corrected graph"})
    ).status_code == 200
    assert len((await tutor.get(queue)).json()) == 1
