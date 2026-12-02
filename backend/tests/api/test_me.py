from httpx import AsyncClient

from tests.helpers import register


async def test_update_profile(client: AsyncClient) -> None:
    await register(client, "tutor")

    response = await client.patch(
        "/api/me",
        json={
            "full_name": "Анна Сергеевна",
            "timezone": "Europe/Kaliningrad",
            "subjects": ["Математика", "Физика", "Математика"],
        },
    )

    assert response.status_code == 200
    me = response.json()
    assert me["full_name"] == "Анна Сергеевна"
    assert me["timezone"] == "Europe/Kaliningrad"
    assert me["tutor"]["subjects"] == ["Математика", "Физика"]


async def test_profile_fields_of_other_roles_are_rejected(client: AsyncClient) -> None:
    await register(client, "tutor")

    response = await client.patch("/api/me", json={"birth_date": "2005-01-01"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "role_required"


async def test_student_name_follows_the_account_name(client: AsyncClient) -> None:
    me = await register(client, "student")

    await client.patch("/api/me", json={"full_name": "Иван Иванов", "birth_date": "2007-02-03"})

    student = (await client.get(f"/api/students/{me['student']['id']}")).json()
    assert student["full_name"] == "Иван Иванов"
    assert student["birth_date"] == "2007-02-03"


async def test_birth_date_must_be_in_the_past(client: AsyncClient) -> None:
    await register(client, "student")

    response = await client.patch("/api/me", json={"birth_date": "2999-01-01"})

    assert response.status_code == 422


async def test_one_user_can_have_several_roles(client: AsyncClient) -> None:
    await register(client, "tutor")

    as_parent = await client.post("/api/me/roles", json={"role": "parent"})
    as_student = await client.post(
        "/api/me/roles", json={"role": "student", "birth_date": "2001-05-06"}
    )

    assert as_parent.status_code == 200
    assert as_student.json()["roles"] == ["tutor", "student", "parent"]
    assert as_student.json()["student"]["birth_date"] == "2001-05-06"
    assert (await client.get("/api/me")).json()["roles"] == ["tutor", "student", "parent"]


async def test_role_cannot_be_added_twice(client: AsyncClient) -> None:
    await register(client, "parent")

    response = await client.post("/api/me/roles", json={"role": "parent"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "role_exists"
