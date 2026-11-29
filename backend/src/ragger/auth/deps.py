"""FastAPI dependency for `X-API-Key`. Not mounted on any route yet: API-04 wires it."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import HTTPException, Request

from ragger.auth.keys import ApiKeyService, AuthError, Principal, Scope

_STATUS = {
    "invalid_key": 401,
    "revoked": 401,
    "insufficient_scope": 403,
    "rate_limited": 429,
}


def require_api_key(scope: Scope) -> Callable[[Request], Principal]:
    def dependency(request: Request) -> Principal:
        service: ApiKeyService = request.app.state.api_keys
        key = request.headers.get("x-api-key", "")
        try:
            client = request.client.host if request.client else "unknown"
            return service.authenticate(key, scope, client)
        except AuthError as exc:
            # Unknown and revoked keys look the same to the caller.
            code = (
                "invalid_api_key"
                if exc.code in ("invalid_key", "revoked")
                else exc.code
            )
            headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
            raise HTTPException(
                status_code=_STATUS[exc.code],
                detail={"error": code, "detail": code},
                headers=headers,
            ) from None

    return dependency
