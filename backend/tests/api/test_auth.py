import re
from datetime import UTC, datetime, timedelta
from uuid import UUID

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.cookies import ACCESS_COOKIE, REFRESH_COOKIE
from app.core.mail import MemoryMailer
from app.core.security import create_access_token
from tests.conftest import ClientFactory
from tests.helpers import PASSWORD, register, unique_email


def with_cookie(make_client: ClientFactory, name: str, value: str) -> AsyncClient:
    """A fresh client that sends exactly one cookie: simulates an old or stolen token."""
    client = make_client()
    client.headers["Cookie"] = f"{name}={value}"
    return client


async def test_register_logs_in(client: AsyncClient) -> None:
    me = await register(client, "tutor", full_name="Анна Петрова")

    assert me["roles"] == ["tutor"]
    assert me["tutor"] == {"subjects": [], "auto_confirm": False, "late_cancel_hours": 24}
    assert me["student"] is None
    response = await client.get("/api/me")
    assert response.status_code == 200
    assert response.json()["full_name"] == "Анна Петрова"


async def test_student_registration_keeps_birth_date(client: AsyncClient) -> None:
    response = await client.post(
        "/api/auth/register",
        json={
            "email": unique_email(),
            "password": PASSWORD,
            "full_name": "Иван",
            "role": "student",
            "birth_date": "2008-04-01",
            "timezone": "Asia/Yekaterinburg",
        },
    )

    assert response.status_code == 201
    me = response.json()
    assert me["roles"] == ["student"]
    assert me["student"]["birth_date"] == "2008-04-01"
    assert me["timezone"] == "Asia/Yekaterinburg"


async def test_auth_cookies_are_http_only_and_scoped(client: AsyncClient) -> None:
    response = await client.post(
        "/api/auth/register",
        json={"email": unique_email(), "password": PASSWORD, "full_name": "A", "role": "parent"},
    )

    cookies = {c.split("=", 1)[0]: c for c in response.headers.get_list("set-cookie")}
    assert "HttpOnly" in cookies[ACCESS_COOKIE]
    assert "SameSite=lax" in cookies[ACCESS_COOKIE]
    assert "Path=/api;" in cookies[ACCESS_COOKIE]
    assert "HttpOnly" in cookies[REFRESH_COOKIE]
    assert "Path=/api/auth" in cookies[REFRESH_COOKIE]


async def test_email_is_unique_case_insensitively(make_client: ClientFactory) -> None:
    await register(make_client(), "tutor", email="Anna.Tutor@example.com")

    response = await make_client().post(
        "/api/auth/register",
        json={
            "email": "anna.tutor@example.com",
            "password": PASSWORD,
            "full_name": "Другая Анна",
            "role": "student",
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


async def test_registration_validates_input(client: AsyncClient) -> None:
    response = await client.post(
        "/api/auth/register",
        json={
            "email": "not-an-email",
            "password": "short",
            "full_name": "",
            "role": "admin",
            "timezone": "Mars/Olympus",
        },
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    fields = {item["loc"][-1] for item in error["details"]}
    assert fields == {"email", "password", "full_name", "role", "timezone"}


async def test_me_requires_login(client: AsyncClient) -> None:
    response = await client.get("/api/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


async def test_login(make_client: ClientFactory) -> None:
    email = unique_email()
    await register(make_client(), "tutor", email=email)
    other_device = make_client()

    response = await other_device.post(
        "/api/auth/login", json={"email": email.upper(), "password": PASSWORD}
    )

    assert response.status_code == 200
    assert response.json()["email"] == email
    assert (await other_device.get("/api/me")).status_code == 200


async def test_login_does_not_reveal_which_part_is_wrong(make_client: ClientFactory) -> None:
    email = unique_email()
    await register(make_client(), "tutor", email=email)
    client = make_client()

    wrong_password = await client.post(
        "/api/auth/login", json={"email": email, "password": "wrong password"}
    )
    unknown_email = await client.post(
        "/api/auth/login", json={"email": unique_email(), "password": PASSWORD}
    )

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()
    assert wrong_password.json()["error"]["code"] == "invalid_credentials"


async def test_expired_or_forged_access_token_is_rejected(make_client: ClientFactory) -> None:
    me = await register(make_client(), "tutor")
    expired = create_access_token(UUID(me["id"]), now=datetime.now(UTC) - timedelta(hours=1))

    expired_client = with_cookie(make_client, ACCESS_COOKIE, expired)
    assert (await expired_client.get("/api/me")).status_code == 401
    forged = with_cookie(make_client, ACCESS_COOKIE, expired[:-4] + "AAAA")
    assert (await forged.get("/api/me")).status_code == 401


async def test_refresh_rotates_the_refresh_token(client: AsyncClient) -> None:
    await register(client, "tutor")
    old_refresh = client.cookies[REFRESH_COOKIE]

    response = await client.post("/api/auth/refresh")

    assert response.status_code == 204
    assert client.cookies[REFRESH_COOKIE] != old_refresh
    assert (await client.get("/api/me")).status_code == 200


async def test_refresh_without_cookie_fails_and_clears_cookies(client: AsyncClient) -> None:
    response = await client.post("/api/auth/refresh")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_refresh_token"
    assert any("Max-Age=0" in c for c in response.headers.get_list("set-cookie"))


async def test_concurrent_refresh_does_not_log_out(make_client: ClientFactory) -> None:
    """Two tabs refresh with the same token at once: one wins, the session survives."""
    client = make_client()
    await register(client, "tutor")
    old_refresh = client.cookies[REFRESH_COOKIE]
    assert (await client.post("/api/auth/refresh")).status_code == 204

    late_tab = with_cookie(make_client, REFRESH_COOKIE, old_refresh)
    assert (await late_tab.post("/api/auth/refresh")).status_code == 401
    assert (await client.post("/api/auth/refresh")).status_code == 204


async def test_reused_refresh_token_ends_the_session(
    make_client: ClientFactory, session: AsyncSession
) -> None:
    client = make_client()
    await register(client, "tutor")
    stolen = client.cookies[REFRESH_COOKIE]
    assert (await client.post("/api/auth/refresh")).status_code == 204
    # Time passes: the replaced token is no longer within the grace period.
    await session.execute(
        text(
            "UPDATE refresh_sessions SET revoked_at = now() - interval '1 hour' "
            "WHERE revoked_at IS NOT NULL"
        )
    )
    await session.commit()

    attacker = with_cookie(make_client, REFRESH_COOKIE, stolen)
    assert (await attacker.post("/api/auth/refresh")).status_code == 401
    # The legitimate user's newer token was revoked together with the whole family.
    assert (await client.post("/api/auth/refresh")).status_code == 401


async def test_logout(make_client: ClientFactory) -> None:
    client = make_client()
    await register(client, "tutor")
    refresh_token = client.cookies[REFRESH_COOKIE]

    response = await client.post("/api/auth/logout")

    assert response.status_code == 204
    assert (await client.get("/api/me")).status_code == 401
    replay = with_cookie(make_client, REFRESH_COOKIE, refresh_token)
    assert (await replay.post("/api/auth/refresh")).status_code == 401


async def test_password_reset(make_client: ClientFactory, mailer: MemoryMailer) -> None:
    email = unique_email()
    old_device = make_client()
    await register(old_device, "tutor", email=email, full_name="Анна")
    client = make_client()

    response = await client.post("/api/auth/password-reset/request", json={"email": email})

    assert response.status_code == 204
    [message] = mailer.outbox
    assert message.to == email
    assert "Анна" in message.body
    match = re.search(r"/reset-password\?token=(\S+)", message.body)
    assert match
    token = match.group(1)

    confirm = await client.post(
        "/api/auth/password-reset/confirm", json={"token": token, "password": "new password 42"}
    )
    assert confirm.status_code == 204

    login_old = await client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert login_old.status_code == 401
    login_new = await client.post(
        "/api/auth/login", json={"email": email, "password": "new password 42"}
    )
    assert login_new.status_code == 200
    # Every device that had a session is logged out.
    assert (await old_device.post("/api/auth/refresh")).status_code == 401
    # The link works only once.
    again = await client.post(
        "/api/auth/password-reset/confirm", json={"token": token, "password": "another one 42"}
    )
    assert again.status_code == 400
    assert again.json()["error"]["code"] == "invalid_token"


async def test_password_reset_for_unknown_email_looks_the_same(
    client: AsyncClient, mailer: MemoryMailer
) -> None:
    response = await client.post("/api/auth/password-reset/request", json={"email": unique_email()})

    assert response.status_code == 204
    assert mailer.outbox == []
