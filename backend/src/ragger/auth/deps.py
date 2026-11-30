"""Server-side Bearer authentication; never accepts request-body identity."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ragger.auth.keys import ApiKeyService, AuthError, Principal, Scope
from ragger.db.store import LOCAL_OWNER

bearer = HTTPBearer(auto_error=False, scheme_name="ApiKeyBearer")

_STATUS = {
    "invalid_key": 401,
    "revoked": 401,
    "insufficient_scope": 403,
    "rate_limited": 429,
}


def require_api_key(scope: Scope) -> Callable[..., Principal]:
    def dependency(
        request: Request,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
    ) -> Principal:
        service: ApiKeyService | None = getattr(request.app.state, "api_keys", None)
        if service is None:
            raise HTTPException(status_code=503, detail={"error": "auth_unavailable"})
        key = credentials.credentials if credentials is not None else ""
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
            headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else {}
            if _STATUS[exc.code] == 401:
                headers["WWW-Authenticate"] = "Bearer"
            raise HTTPException(
                status_code=_STATUS[exc.code],
                detail={"error": code, "detail": code},
                headers=headers,
            ) from None

    return dependency


def require_api_key_if_configured(scope: Scope) -> Callable[..., Principal]:
    """Gate ingest when api_keys is set; local R0 stays open without pepper."""

    def dependency(
        request: Request,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
    ) -> Principal:
        service: ApiKeyService | None = getattr(request.app.state, "api_keys", None)
        if service is None:
            return Principal(
                kind="local",
                id=LOCAL_OWNER,
                owner_id=LOCAL_OWNER,
                group_ids=frozenset(),
            )
        key = credentials.credentials if credentials is not None else ""
        try:
            client = request.client.host if request.client else "unknown"
            return service.authenticate(key, scope, client)
        except AuthError as exc:
            code = (
                "invalid_api_key"
                if exc.code in ("invalid_key", "revoked")
                else exc.code
            )
            headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else {}
            if _STATUS[exc.code] == 401:
                headers["WWW-Authenticate"] = "Bearer"
            raise HTTPException(
                status_code=_STATUS[exc.code],
                detail={"error": code, "detail": code},
                headers=headers,
            ) from None

    return dependency
