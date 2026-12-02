from fastapi import FastAPI
from httpx import AsyncClient

from app.core.errors import AppError


async def test_unknown_route_uses_error_format(client: AsyncClient) -> None:
    response = await client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "not_found", "message": "Not Found", "details": None}
    }


async def test_app_error_is_mapped_to_response(app: FastAPI, client: AsyncClient) -> None:
    @app.get("/api/_test/conflict")
    async def conflict() -> None:
        raise AppError("slot_taken", "This slot is already booked", status_code=409)

    response = await client.get("/api/_test/conflict")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "slot_taken"
    assert response.json()["error"]["message"] == "This slot is already booked"


async def test_validation_error_lists_fields(app: FastAPI, client: AsyncClient) -> None:
    @app.get("/api/_test/items/{item_id}")
    async def item(item_id: int) -> dict[str, int]:
        return {"id": item_id}

    response = await client.get("/api/_test/items/not-a-number")

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["loc"] == ["path", "item_id"]


async def test_unhandled_error_hides_internals(app: FastAPI) -> None:
    from httpx import ASGITransport

    @app.get("/api/_test/boom")
    async def boom() -> None:
        raise RuntimeError("secret internal detail")

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/_test/boom")

    assert response.status_code == 500
    assert response.json()["error"] == {
        "code": "internal_error",
        "message": "Internal server error",
        "details": None,
    }
    assert "secret" not in response.text
