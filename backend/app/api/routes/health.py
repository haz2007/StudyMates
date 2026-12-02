from typing import Annotated, Literal

import structlog
from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session

router = APIRouter(tags=["health"])
logger = structlog.get_logger(__name__)

CheckStatus = Literal["ok", "error"]


class HealthChecks(BaseModel):
    database: CheckStatus


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    checks: HealthChecks


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse, "description": "A dependency is unavailable"}},
)
async def health(
    response: Response, session: Annotated[AsyncSession, Depends(get_session)]
) -> HealthResponse:
    """Liveness + readiness: the API is up and can reach the database."""
    database: CheckStatus = "ok"
    try:
        await session.execute(text("SELECT 1"))
    except Exception:
        logger.warning("health_database_unavailable", exc_info=True)
        database = "error"

    healthy = database == "ok"
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if healthy else "degraded",
        version=get_settings().app_version,
        checks=HealthChecks(database=database),
    )
