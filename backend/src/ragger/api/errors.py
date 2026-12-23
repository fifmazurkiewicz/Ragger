"""JSON errors aligned with OpenAPI."""

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict


class ErrorBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    error: str
    detail: str | None = None
    trace_id: str | None = None


GROUP_REQUIRED = "group_required"  # D-142: 422, document without any group


def api_error(
    status: int,
    error: str,
    detail: str | None = None,
    *,
    headers: dict[str, str] | None = None,
) -> HTTPException:
    return HTTPException(
        status_code=status,
        detail=ErrorBody(error=error, detail=detail).model_dump(),
        headers=headers,
    )


# RG-ERROR-CONTRACT: framework-level failures (unknown route, wrong method) get a
# stable code instead of the catch-all "error".
GENERIC_CODES = {404: "not_found", 405: "method_not_allowed"}

# Closed catalog of error codes on the SimplyBot-facing /v1 surface
# (/v1/search, /v1/answer, /v1/chunks/{id}): code -> (statuses, meaning for the client).
# Adding a code is backward compatible (docs/api/versioning.md, rule 1) but must be
# added here and in docs/api/errors.md; tests/test_error_contract.py enforces both.
ERROR_CATALOG: dict[str, tuple[frozenset[int], str]] = {
    "invalid_request": (frozenset({422}), "Request body or parameters invalid."),
    "invalid_scope": (frozenset({400}), "`scope` malformed (e.g. bad doc id)."),
    "invalid_api_key": (frozenset({401}), "Missing, unknown, revoked or expired key."),
    "invalid_session": (frozenset({401}), "Session cookie is unknown or expired."),
    "insufficient_scope": (frozenset({403}), "Key lacks the required scope."),
    "forbidden_group": (frozenset({403}), "`scope` names a group the key lacks."),
    "not_found": (frozenset({404}), "Chunk missing or not visible (indistinct)."),
    "conversation_not_found": (frozenset({404}), "Unknown or foreign conversation."),
    "method_not_allowed": (frozenset({405}), "Wrong HTTP method."),
    "not_acceptable": (frozenset({406}), "Unsupported `Accept`."),
    "rate_limited": (frozenset({429}), "Retry after `Retry-After` seconds."),
    "budget_exceeded": (
        frozenset({429}),
        "Daily cost budget of the key used up; retry after `Retry-After` seconds.",
    ),
    "index_unavailable": (frozenset({503}), "Index down; knowledge unavailable."),
    "auth_unavailable": (frozenset({503}), "Auth not configured on the server."),
}
# Statuses that carry `Retry-After` (seconds, integer >= 1).
RETRY_AFTER_STATUSES = frozenset({429})
