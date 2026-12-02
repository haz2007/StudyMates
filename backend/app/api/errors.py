"""The error format (see app/core/errors.py) as an OpenAPI schema for the frontend types."""

from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


# "default" also stops FastAPI from documenting its own 422 shape, which we do not use.
ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    "default": {"model": ErrorResponse, "description": "Error"}
}
