"""JSON errors aligned with OpenAPI."""

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict


class ErrorBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    error: str
    detail: str | None = None
    trace_id: str | None = None


def api_error(status: int, error: str, detail: str | None = None) -> HTTPException:
    return HTTPException(
        status_code=status,
        detail=ErrorBody(error=error, detail=detail).model_dump(),
    )
