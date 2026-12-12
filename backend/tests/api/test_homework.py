from httpx import AsyncClient

from tests.conftest import ClientFactory
from tests.helpers import MINOR_BIRTH_DATE, accept, invite_guardian, register, tutor_with_student


async def test_tutor_assigns_and_reviews_work_submitted_by_student_and_parent(
    make_client: ClientFactory,
) -> None:
    tutor, student, parent, stranger = (make_client() for _ in range(4))
    me = await tutor_with_student(tutor, student, birth_date=MINOR_BIRTH_DATE)
    student_id = me["student"]["id"]
    await register(parent, "parent")
    await accept(parent, await invite_guardian(student, student_id))
    await register(stranger, "tutor")

    [tutoring] = (await tutor.get("/api/tutor/students")).json()
    path = f"/api/students/{student_id}/homework"
    assignment = {"tutoring_id": tutoring["id"], "instructions": "Solve problem 12"}
    assert (await student.post(path, json=assignment)).status_code == 403
    assert (await stranger.get(path)).status_code == 404
    assigned = await tutor.post(path, json=assignment)
    assert assigned.status_code == 201, assigned.text
    item = assigned.json()
    assert item["can_submit"] is False
    assert item["can_review"] is False

    work = f"{path}/{item['id']}"
    assert (await tutor.post(f"{work}/submit", json={"text": "No"})).status_code == 403
    submitted = await student.post(f"{work}/submit", json={"text": "Answer 2"})
    assert submitted.json()["submitted_by_parent"] is False
    repeated = await student.post(f"{work}/submit", json={"text": "Again"})
    assert repeated.status_code == 409
    assert (await list_work(tutor, path))["can_review"] is True

    review = {"text": "Check the sign", "accepted": False}
    assert (await parent.post(f"{work}/review", json=review)).status_code == 403
    returned = await tutor.post(f"{work}/review", json=review)
    assert returned.json()["accepted"] is False
    assert (await list_work(parent, path))["can_submit"] is True

    corrected = await parent.post(f"{work}/submit", json={"text": "Answer -2"})
    assert corrected.json()["submitted_by_parent"] is True
    assert corrected.json()["review"] is None
    accepted = await tutor.post(f"{work}/review", json={"text": "Correct", "accepted": True})
    assert accepted.json()["accepted"] is True
    assert (await list_work(student, path))["review"] == "Correct"


async def list_work(client: AsyncClient, path: str) -> dict[str, object]:
    response = await client.get(path)
    assert response.status_code == 200, response.text
    [item] = response.json()
    return dict(item)
