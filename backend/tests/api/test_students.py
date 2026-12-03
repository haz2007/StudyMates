"""Family access through the API: consent, permissions, children without accounts."""

from typing import Any

from httpx import AsyncClient

from tests.conftest import ClientFactory
from tests.helpers import (
    ADULT_BIRTH_DATE,
    MINOR_BIRTH_DATE,
    accept,
    invite_guardian,
    invite_student,
    register,
    tutor_with_student,
)

NO_FINANCE = {"schedule": True, "homework": True, "finance": False, "feedback": False}


async def get_student(client: AsyncClient, student_id: str) -> dict[str, Any]:
    response = await client.get(f"/api/students/{student_id}")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def test_tutor_and_student_see_each_other(make_client: ClientFactory) -> None:
    tutor, student = make_client(), make_client()
    me = await tutor_with_student(tutor, student)
    student_id = me["student"]["id"]

    seen_by_tutor = await get_student(tutor, student_id)
    seen_by_student = await get_student(student, student_id)

    assert seen_by_tutor["full_name"] == "Иван Ученик"
    assert seen_by_tutor["tutorings"][0]["tutor_name"] == "Анна Репетитор"
    assert seen_by_tutor["tutorings"][0]["price_kopecks"] == 150_000
    assert "student.edit" not in seen_by_tutor["allowed_actions"]
    assert "student.edit" in seen_by_student["allowed_actions"]
    assert seen_by_student["guardian_consent_required"] is True


async def test_stranger_does_not_see_a_student(make_client: ClientFactory) -> None:
    tutor, student, stranger = make_client(), make_client(), make_client()
    me = await tutor_with_student(tutor, student)
    await register(stranger, "tutor")

    response = await stranger.get(f"/api/students/{me['student']['id']}")

    assert response.status_code == 404


async def test_tutor_does_not_see_another_tutors_price(make_client: ClientFactory) -> None:
    tutor, other_tutor, student = make_client(), make_client(), make_client()
    me = await tutor_with_student(tutor, student)
    await register(other_tutor, "tutor", full_name="Борис")
    await accept(student, await invite_student(other_tutor, subject="Физика", price_kopecks=99_000))

    tutorings = (await get_student(other_tutor, me["student"]["id"]))["tutorings"]

    prices = {item["tutor_name"]: item["price_kopecks"] for item in tutorings}
    assert prices == {"Анна Репетитор": None, "Борис": 99_000}


async def test_adult_student_decides_what_a_parent_sees(make_client: ClientFactory) -> None:
    tutor, student, parent = make_client(), make_client(), make_client()
    me = await tutor_with_student(tutor, student, birth_date=ADULT_BIRTH_DATE)
    student_id = me["student"]["id"]
    await register(parent, "parent")

    # The tutor invites the parent: an adult student has to agree first.
    await accept(parent, await invite_guardian(tutor, student_id, permissions=NO_FINANCE))
    [child] = (await parent.get("/api/children")).json()
    assert child["consent_status"] == "pending"
    assert child["student"] is None
    assert (await parent.get(f"/api/students/{student_id}")).status_code == 404

    [guardian] = (await get_student(student, student_id))["guardians"]
    assert guardian["consent_status"] == "pending"
    consent = await student.post(f"/api/guardian-links/{guardian['link_id']}/consent")
    assert consent.status_code == 204

    seen_by_parent = await get_student(parent, student_id)
    assert seen_by_parent["allowed_actions"] == [
        "student.view",
        "student.schedule",
        "student.homework",
    ]
    # No access to finances: prices are hidden.
    assert seen_by_parent["tutorings"][0]["price_kopecks"] is None


async def test_parent_of_a_minor_needs_no_consent(make_client: ClientFactory) -> None:
    tutor, student, parent = make_client(), make_client(), make_client()
    me = await tutor_with_student(tutor, student, birth_date=MINOR_BIRTH_DATE)
    await register(parent, "parent")

    await accept(parent, await invite_guardian(tutor, me["student"]["id"]))

    [child] = (await parent.get("/api/children")).json()
    assert child["consent_status"] == "not_required"
    assert child["student"]["tutorings"][0]["price_kopecks"] == 150_000


async def test_only_the_student_gives_consent(make_client: ClientFactory) -> None:
    tutor, student, parent = make_client(), make_client(), make_client()
    me = await tutor_with_student(tutor, student)
    await register(parent, "parent")
    result = await accept(parent, await invite_guardian(tutor, me["student"]["id"]))
    link_id = result["guardian_link_id"]

    by_parent = await parent.post(f"/api/guardian-links/{link_id}/consent")
    by_tutor = await tutor.post(f"/api/guardian-links/{link_id}/consent")

    assert by_parent.status_code == 403
    assert by_tutor.status_code == 403


async def test_adult_student_changes_and_revokes_parent_access(
    make_client: ClientFactory,
) -> None:
    student, parent = make_client(), make_client()
    me = await register(student, "student", birth_date=ADULT_BIRTH_DATE)
    student_id = me["student"]["id"]
    await register(parent, "parent")
    link_id = (await accept(parent, await invite_guardian(student, student_id)))["guardian_link_id"]

    changed = await student.patch(
        f"/api/guardian-links/{link_id}", json={"permissions": NO_FINANCE}
    )
    assert changed.status_code == 204
    assert (await parent.get("/api/children")).json()[0]["permissions"] == NO_FINANCE
    # A parent cannot give themselves more rights.
    own = await parent.patch(
        f"/api/guardian-links/{link_id}",
        json={"permissions": dict.fromkeys(NO_FINANCE, True)},
    )
    assert own.status_code == 403

    revoked = await student.delete(f"/api/guardian-links/{link_id}")
    assert revoked.status_code == 204
    assert (await parent.get("/api/children")).json() == []
    assert (await parent.get(f"/api/students/{student_id}")).status_code == 404


async def test_minor_cannot_remove_a_parent_but_parent_can_leave(
    make_client: ClientFactory,
) -> None:
    tutor, student, parent = make_client(), make_client(), make_client()
    me = await tutor_with_student(tutor, student, birth_date=MINOR_BIRTH_DATE)
    await register(parent, "parent")
    link_id = (await accept(parent, await invite_guardian(tutor, me["student"]["id"])))[
        "guardian_link_id"
    ]

    by_minor = await student.delete(f"/api/guardian-links/{link_id}")
    by_parent = await parent.delete(f"/api/guardian-links/{link_id}")

    assert by_minor.status_code == 403
    assert by_parent.status_code == 204


async def test_birth_date_is_locked_while_parents_are_linked(make_client: ClientFactory) -> None:
    tutor, student, parent = make_client(), make_client(), make_client()
    await tutor_with_student(tutor, student, birth_date=MINOR_BIRTH_DATE)
    me = (await student.get("/api/me")).json()
    await register(parent, "parent")
    await accept(parent, await invite_guardian(tutor, me["student"]["id"]))

    response = await student.patch("/api/me", json={"birth_date": "1999-01-01"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "birth_date_locked"


async def test_parent_manages_a_child_without_account(make_client: ClientFactory) -> None:
    parent, tutor, second_parent = make_client(), make_client(), make_client()
    await register(parent, "parent")
    await register(tutor, "tutor")
    await register(second_parent, "parent")

    created = await parent.post(
        "/api/children", json={"full_name": "Маша", "birth_date": "2015-03-08"}
    )
    assert created.status_code == 201
    child = created.json()
    assert child["has_account"] is False
    assert set(child["allowed_actions"]) >= {"student.edit", "student.manage_guardians"}

    renamed = await parent.patch(f"/api/students/{child['id']}", json={"full_name": "Мария"})
    assert renamed.json()["full_name"] == "Мария"

    # The parent invites the second parent with limited rights.
    token = await invite_guardian(parent, child["id"], permissions=NO_FINANCE)
    await accept(second_parent, token)
    seen = await get_student(second_parent, child["id"])
    assert "student.edit" not in seen["allowed_actions"]
    assert (
        await second_parent.patch(f"/api/students/{child['id']}", json={"full_name": "X"})
    ).status_code == 403

    # The tutor works with the child but does not edit their profile.
    await accept(parent, await invite_student(tutor), student_id=child["id"])
    assert (
        await tutor.patch(f"/api/students/{child['id']}", json={"full_name": "Y"})
    ).status_code == 403


async def test_last_parent_of_a_child_without_account_cannot_leave(
    make_client: ClientFactory,
) -> None:
    parent, second_parent = make_client(), make_client()
    await register(parent, "parent")
    await register(second_parent, "parent")
    child = (await parent.post("/api/children", json={"full_name": "Маша"})).json()
    [own] = child["guardians"]
    assert "guardian_link.revoke" not in own["allowed_actions"]

    alone = await parent.delete(f"/api/guardian-links/{own['link_id']}")
    assert alone.status_code == 409
    assert alone.json()["error"]["code"] == "last_guardian"

    # With a second parent in charge, the first one may leave.
    await accept(second_parent, await invite_guardian(parent, child["id"]))
    guardians = (await get_student(parent, child["id"]))["guardians"]
    assert all("guardian_link.revoke" in g["allowed_actions"] for g in guardians)
    assert (await parent.delete(f"/api/guardian-links/{own['link_id']}")).status_code == 204
    # Now the second parent is the last one.
    [last] = (await get_student(second_parent, child["id"]))["guardians"]
    assert (await second_parent.delete(f"/api/guardian-links/{last['link_id']}")).status_code == 409


async def test_guardian_link_actions_follow_the_policy(make_client: ClientFactory) -> None:
    tutor, student, parent = make_client(), make_client(), make_client()
    me = await tutor_with_student(tutor, student, birth_date=ADULT_BIRTH_DATE)
    await register(parent, "parent")
    await accept(parent, await invite_guardian(tutor, me["student"]["id"]))

    [seen_by_student] = (await get_student(student, me["student"]["id"]))["guardians"]
    [seen_by_tutor] = (await get_student(tutor, me["student"]["id"]))["guardians"]

    assert seen_by_student["allowed_actions"] == [
        "guardian_link.consent",
        "guardian_link.edit",
        "guardian_link.revoke",
    ]
    assert seen_by_tutor["allowed_actions"] == []


async def test_children_require_the_parent_role(client: AsyncClient) -> None:
    await register(client, "tutor")

    response = await client.post("/api/children", json={"full_name": "Маша"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "role_required"
    assert (await client.get("/api/children")).json() == []


async def test_tutor_updates_lesson_terms(make_client: ClientFactory) -> None:
    tutor, student, other = make_client(), make_client(), make_client()
    await tutor_with_student(tutor, student)
    await register(other, "tutor")
    [item] = (await tutor.get("/api/tutor/students")).json()

    updated = await tutor.patch(
        f"/api/tutor/students/{item['id']}",
        json={"price_kopecks": 200_000, "duration_minutes": 90, "format": "offline"},
    )
    by_student = await student.patch(f"/api/tutor/students/{item['id']}", json={"price_kopecks": 1})
    by_other_tutor = await other.patch(
        f"/api/tutor/students/{item['id']}", json={"price_kopecks": 1}
    )

    assert updated.status_code == 200
    assert updated.json()["price_kopecks"] == 200_000
    assert updated.json()["duration_minutes"] == 90
    assert updated.json()["format"] == "offline"
    assert by_student.status_code == 403
    assert by_other_tutor.status_code == 404


async def test_tutor_list_requires_the_tutor_role(client: AsyncClient) -> None:
    await register(client, "student")

    response = await client.get("/api/tutor/students")

    assert response.status_code == 403
