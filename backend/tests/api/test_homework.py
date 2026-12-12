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


async def test_files_are_scoped_and_upload_links_cannot_be_reused(
    make_client: ClientFactory,
) -> None:
    tutor, student, stranger = (make_client() for _ in range(3))
    me = await tutor_with_student(tutor, student)
    await register(stranger, "tutor")
    [tutoring] = (await tutor.get("/api/tutor/students")).json()
    path = f"/api/students/{me['student']['id']}/homework"
    item = (
        await tutor.post(
            path, json={"tutoring_id": tutoring["id"], "instructions": "Read the file"}
        )
    ).json()
    work = f"{path}/{item['id']}"
    files = f"{work}/files"
    assert (await student.post(f"{files}/prepare", json={"name": "help.txt"})).status_code == 403
    assert (await tutor.post(f"{files}/prepare", json={"name": "../x"})).status_code == 422
    prepared = await tutor.post(f"{files}/prepare", json={"name": "work.txt"})
    assert prepared.status_code == 200, prepared.text
    upload = prepared.json()["url"]
    assert (await student.put(upload, content=b"unauthorized")).status_code == 403
    assert (await tutor.put(upload, content=b"x" * (5 * 1024 * 1024 + 1))).status_code == 413
    assert (await tutor.put(upload, content=b"Task 12")).status_code == 204
    assert (await tutor.put(upload, content=b"New task")).status_code == 409
    downloaded = await student.get(f"{files}/assignment")
    assert downloaded.content == b"Task 12"
    assert downloaded.headers["content-disposition"].startswith("attachment;")
    assert (await stranger.get(f"{files}/assignment")).status_code == 404

    await student.post(f"{work}/submit", json={"text": "My answer"})
    response = await student.post(f"{files}/prepare", json={"name": "answer.txt"})
    assert response.status_code == 200, response.text
    old_url = response.json()["url"]
    assert (await student.put(old_url, content=b"Answer")).status_code == 204
    await tutor.post(f"{work}/review", json={"text": "Try again", "accepted": False})
    await student.post(f"{work}/submit", json={"text": "New answer"})
    assert (await student.put(old_url, content=b"Old answer")).status_code == 403
    assert (await tutor.get(f"{files}/submission")).status_code == 404
