import re

from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.mail import MemoryMailer
from app.core.security import hash_token
from app.models import Invitation
from tests.conftest import ClientFactory
from tests.helpers import (
    ADULT_BIRTH_DATE,
    accept,
    invite_guardian,
    invite_student,
    register,
    token_from_url,
    unique_email,
)


async def test_tutor_invites_a_student(make_client: ClientFactory) -> None:
    tutor, student = make_client(), make_client()
    await register(tutor, "tutor", full_name="Анна Репетитор")
    token = await invite_student(tutor, subject="Физика", price_kopecks=180_000)

    preview = await make_client().post("/api/invitations/lookup", json={"token": token})
    assert preview.status_code == 200
    assert preview.json()["inviter_name"] == "Анна Репетитор"
    assert preview.json()["status"] == "pending"
    assert preview.json()["student_terms"]["subject"] == "Физика"

    me = await register(student, "student", full_name="Иван")
    result = await accept(student, token)

    assert result["kind"] == "student"
    assert result["student_id"] == me["student"]["id"]
    [item] = (await tutor.get("/api/tutor/students")).json()
    assert item["student"] == {"id": me["student"]["id"], "full_name": "Иван", "has_account": True}
    assert item["price_kopecks"] == 180_000
    assert item["subject"] == "Физика"
    invitations = (await tutor.get("/api/invitations")).json()
    assert invitations[0]["status"] == "accepted"


async def test_invitation_email_contains_the_link(
    make_client: ClientFactory, mailer: MemoryMailer
) -> None:
    tutor = make_client()
    await register(tutor, "tutor", full_name="Анна")
    email = unique_email("student")

    token = await invite_student(tutor, email=email, subject="Химия")

    [message] = mailer.outbox
    assert message.to == email
    assert "Анна" in message.subject
    assert "Химия" in message.body
    assert re.search(rf"/invite/{re.escape(token)}\b", message.body)


async def test_only_a_hash_of_the_token_is_stored(
    make_client: ClientFactory, session: AsyncSession
) -> None:
    tutor = make_client()
    await register(tutor, "tutor")
    token = await invite_student(tutor)

    stored = (await session.scalars(select(Invitation.token_hash))).all()

    assert stored == [hash_token(token)]


async def test_only_tutors_invite_students(client: AsyncClient) -> None:
    await register(client, "student")

    response = await client.post(
        "/api/invitations",
        json={
            "kind": "student",
            "subject": "Математика",
            "price_kopecks": 100_000,
            "duration_minutes": 60,
            "format": "online",
        },
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "role_required"


async def test_accepting_requires_login(make_client: ClientFactory) -> None:
    tutor = make_client()
    await register(tutor, "tutor")
    token = await invite_student(tutor)

    response = await make_client().post("/api/invitations/accept", json={"token": token})

    assert response.status_code == 401


async def test_invitation_works_once(make_client: ClientFactory) -> None:
    tutor, first, second = make_client(), make_client(), make_client()
    await register(tutor, "tutor")
    await register(first, "student")
    await register(second, "student")
    token = await invite_student(tutor)
    await accept(first, token)

    response = await second.post("/api/invitations/accept", json={"token": token})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invitation_used"


async def test_revoked_invitation(make_client: ClientFactory) -> None:
    tutor, student = make_client(), make_client()
    await register(tutor, "tutor")
    await register(student, "student")
    created = await tutor.post(
        "/api/invitations",
        json={
            "kind": "student",
            "subject": "Математика",
            "price_kopecks": 0,
            "duration_minutes": 45,
            "format": "offline",
        },
    )
    invitation = created.json()["invitation"]

    revoke = await tutor.delete(f"/api/invitations/{invitation['id']}")
    response = await student.post(
        "/api/invitations/accept", json={"token": token_from_url(created.json()["url"])}
    )

    assert revoke.status_code == 204
    assert response.status_code == 410
    assert response.json()["error"]["code"] == "invitation_revoked"
    assert (await tutor.get("/api/invitations")).json()[0]["status"] == "revoked"


async def test_accepted_invitation_cannot_be_revoked(make_client: ClientFactory) -> None:
    tutor, student = make_client(), make_client()
    await register(tutor, "tutor")
    await register(student, "student")
    await accept(student, await invite_student(tutor))
    [invitation] = (await tutor.get("/api/invitations")).json()

    response = await tutor.delete(f"/api/invitations/{invitation['id']}")

    assert response.status_code == 409


async def test_others_cannot_revoke_an_invitation(make_client: ClientFactory) -> None:
    tutor, other = make_client(), make_client()
    await register(tutor, "tutor")
    await register(other, "tutor")
    await invite_student(tutor)
    [invitation] = (await tutor.get("/api/invitations")).json()

    response = await other.delete(f"/api/invitations/{invitation['id']}")

    assert response.status_code == 404


async def test_expired_invitation(make_client: ClientFactory, session: AsyncSession) -> None:
    tutor, student = make_client(), make_client()
    await register(tutor, "tutor")
    await register(student, "student")
    token = await invite_student(tutor)
    await session.execute(text("UPDATE invitations SET expires_at = now() - interval '1 minute'"))
    await session.commit()

    response = await student.post("/api/invitations/accept", json={"token": token})

    assert response.status_code == 410
    assert response.json()["error"]["code"] == "invitation_expired"


async def test_unknown_token(client: AsyncClient) -> None:
    response = await client.post("/api/invitations/lookup", json={"token": "x" * 43})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "invitation_not_found"


async def test_own_invitation_cannot_be_accepted(client: AsyncClient) -> None:
    await register(client, "tutor")
    token = await invite_student(client)

    response = await client.post("/api/invitations/accept", json={"token": token})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "own_invitation"


async def test_accepting_gives_the_student_role(make_client: ClientFactory) -> None:
    tutor, colleague = make_client(), make_client()
    await register(tutor, "tutor")
    await register(colleague, "tutor")

    await accept(colleague, await invite_student(tutor, subject="Английский"))

    assert (await colleague.get("/api/me")).json()["roles"] == ["tutor", "student"]


async def test_same_subject_twice_is_a_conflict(make_client: ClientFactory) -> None:
    tutor, student = make_client(), make_client()
    await register(tutor, "tutor")
    await register(student, "student")
    await accept(student, await invite_student(tutor, subject="Математика"))

    response = await student.post(
        "/api/invitations/accept",
        json={"token": await invite_student(tutor, subject="Математика")},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "already_linked"


async def test_parent_accepts_for_a_child_without_account(make_client: ClientFactory) -> None:
    tutor, parent = make_client(), make_client()
    await register(tutor, "tutor")
    await register(parent, "parent")
    child = (await parent.post("/api/children", json={"full_name": "Маша"})).json()

    result = await accept(parent, await invite_student(tutor), student_id=child["id"])

    assert result["student_id"] == child["id"]
    [item] = (await tutor.get("/api/tutor/students")).json()
    assert item["student"] == {"id": child["id"], "full_name": "Маша", "has_account": False}
    # The parent did not become a student.
    assert (await parent.get("/api/me")).json()["roles"] == ["parent"]


async def test_stranger_cannot_accept_for_someone_elses_child(make_client: ClientFactory) -> None:
    tutor, parent, stranger = make_client(), make_client(), make_client()
    await register(tutor, "tutor")
    await register(parent, "parent")
    await register(stranger, "parent")
    child = (await parent.post("/api/children", json={"full_name": "Маша"})).json()

    response = await stranger.post(
        "/api/invitations/accept",
        json={"token": await invite_student(tutor), "student_id": child["id"]},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "student_not_found"


async def test_student_invites_a_parent(make_client: ClientFactory) -> None:
    student, parent = make_client(), make_client()
    me = await register(student, "student", birth_date=ADULT_BIRTH_DATE, full_name="Иван")
    student_id = me["student"]["id"]
    token = await invite_guardian(
        student,
        student_id,
        permissions={
            "schedule": True,
            "homework": True,
            "finance": False,
            "feedback": False,
        },
    )
    await register(parent, "parent")

    result = await accept(parent, token)

    assert result["kind"] == "guardian"
    [child] = (await parent.get("/api/children")).json()
    # Invited by the adult student themselves: that is consent.
    assert child["consent_status"] == "granted"
    assert child["student"]["full_name"] == "Иван"
    assert child["permissions"] == {
        "schedule": True,
        "homework": True,
        "finance": False,
        "feedback": False,
    }


async def test_guardian_invitation_requires_access_to_the_student(
    make_client: ClientFactory,
) -> None:
    student, stranger = make_client(), make_client()
    me = await register(student, "student")
    await register(stranger, "tutor")

    response = await stranger.post(
        "/api/invitations",
        json={"kind": "guardian", "student_id": me["student"]["id"]},
    )

    assert response.status_code == 404


async def test_student_cannot_be_their_own_guardian(make_client: ClientFactory) -> None:
    tutor, student = make_client(), make_client()
    await register(tutor, "tutor")
    me = await register(student, "student")
    await accept(student, await invite_student(tutor))
    token = await invite_guardian(tutor, me["student"]["id"])

    response = await student.post("/api/invitations/accept", json={"token": token})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "own_invitation"


async def test_guardian_cannot_link_twice(make_client: ClientFactory) -> None:
    student, parent = make_client(), make_client()
    me = await register(student, "student")
    await register(parent, "parent")
    await accept(parent, await invite_guardian(student, me["student"]["id"]))

    response = await parent.post(
        "/api/invitations/accept",
        json={"token": await invite_guardian(student, me["student"]["id"])},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "already_linked"


async def test_resending_gives_a_new_link_and_mails_it_again(
    make_client: ClientFactory, mailer: MemoryMailer
) -> None:
    tutor = make_client()
    await register(tutor, "tutor")
    email = unique_email("student")
    old_token = await invite_student(tutor, email=email)
    [invitation] = (await tutor.get("/api/invitations")).json()

    response = await tutor.post(f"/api/invitations/{invitation['id']}/resend")

    assert response.status_code == 200, response.text
    new_token = response.json()["url"].rsplit("/", 1)[-1]
    assert new_token != old_token
    assert response.json()["invitation"]["status"] == "pending"
    assert [message.to for message in mailer.outbox] == [email, email]
    # Only the newest link works.
    old = await tutor.post("/api/invitations/lookup", json={"token": old_token})
    new = await tutor.post("/api/invitations/lookup", json={"token": new_token})
    assert old.status_code == 404
    assert new.status_code == 200


async def test_an_accepted_invitation_is_not_resent(make_client: ClientFactory) -> None:
    tutor, student, stranger = make_client(), make_client(), make_client()
    await register(tutor, "tutor")
    await register(student, "student")
    await register(stranger, "tutor")
    token = await invite_student(tutor)
    [invitation] = (await tutor.get("/api/invitations")).json()
    await accept(student, token)

    used = await tutor.post(f"/api/invitations/{invitation['id']}/resend")
    foreign = await stranger.post(f"/api/invitations/{invitation['id']}/resend")

    assert used.status_code == 409
    assert used.json()["error"]["code"] == "invitation_used"
    assert foreign.status_code == 404
