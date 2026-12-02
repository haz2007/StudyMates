from collections.abc import AsyncIterator

from fastapi import FastAPI
from httpx import AsyncClient

from app.core.db import get_session


async def test_health_ok(client: AsyncClient) -> None:
    response = await client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"] == {"database": "ok"}
    assert body["version"]


async def test_health_reports_unavailable_database(app: FastAPI, client: AsyncClient) -> None:
    class BrokenSession:
        async def execute(self, *_: object) -> None:
            raise ConnectionError("database is down")

    async def broken_session() -> AsyncIterator[BrokenSession]:
        yield BrokenSession()

    app.dependency_overrides[get_session] = broken_session

    response = await client.get("/api/health")

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["checks"] == {"database": "error"}


async def test_request_id_is_generated(client: AsyncClient) -> None:
    response = await client.get("/api/health")

    assert len(response.headers["X-Request-ID"]) == 32


async def test_request_id_is_passed_through(client: AsyncClient) -> None:
    response = await client.get("/api/health", headers={"X-Request-ID": "abc-123"})

    assert response.headers["X-Request-ID"] == "abc-123"
