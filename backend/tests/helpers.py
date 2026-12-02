"""Shortcuts for API tests: register people and connect them the way the UI would."""

from datetime import date
from typing import Any
from uuid import uuid4

from httpx import AsyncClient

PASSWORD = "correct horse battery staple"
ADULT_BIRTH_DATE = date(2000, 1, 15)
MINOR_BIRTH_DATE = date(2012, 9, 1)


def unique_email(prefix: str = "user") -> str:
    return f"{prefix}-{uuid4().hex[:8]}@example.com"


async def register(
    client: AsyncClient,
    role: str,
    *,
    email: str | None = None,
    full_name: str | None = None,
    birth_date: date | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "email": email or unique_email(role),
        "password": PASSWORD,
        "full_name": full_name or f"Test {role.title()}",
        "role": role,
    }
    if birth_date is not None:
        payload["birth_date"] = birth_date.isoformat()
    response = await client.post("/api/auth/register", json=payload)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def token_from_url(url: str) -> str:
    return url.rsplit("/", 1)[-1]


async def invite_student(
    tutor: AsyncClient,
    *,
    subject: str = "Математика",
    price_kopecks: int = 150_000,
    duration_minutes: int = 60,
    lesson_format: str = "online",
    email: str | None = None,
) -> str:
    """The tutor creates a student invitation; returns its token."""
    response = await tutor.post(
        "/api/invitations",
        json={
            "kind": "student",
            "subject": subject,
            "price_kopecks": price_kopecks,
            "duration_minutes": duration_minutes,
            "format": lesson_format,
            "email": email,
        },
    )
    assert response.status_code == 201, response.text
    return token_from_url(response.json()["url"])


async def invite_guardian(
    inviter: AsyncClient,
    student_id: str,
    *,
    permissions: dict[str, bool] | None = None,
    email: str | None = None,
) -> str:
    payload: dict[str, Any] = {"kind": "guardian", "student_id": student_id, "email": email}
    if permissions is not None:
        payload["permissions"] = permissions
    response = await inviter.post("/api/invitations", json=payload)
    assert response.status_code == 201, response.text
    return token_from_url(response.json()["url"])


async def accept(client: AsyncClient, token: str, student_id: str | None = None) -> dict[str, Any]:
    response = await client.post(
        "/api/invitations/accept", json={"token": token, "student_id": student_id}
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def tutor_with_student(
    tutor: AsyncClient, student: AsyncClient, *, birth_date: date | None = ADULT_BIRTH_DATE
) -> dict[str, Any]:
    """Register a tutor and a student and link them; returns the student's `me`."""
    await register(tutor, "tutor", full_name="Анна Репетитор")
    me = await register(student, "student", full_name="Иван Ученик", birth_date=birth_date)
    await accept(student, await invite_student(tutor))
    return me
