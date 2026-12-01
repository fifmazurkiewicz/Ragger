"""Server-side Bearer authentication; never accepts request-body identity."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ragger.auth.keys import ApiKeyService, AuthError, Principal, Scope
from ragger.db.store import LOCAL_OWNER
from ragger.db.users import UserStore

bearer = HTTPBearer(auto_error=False, scheme_name="ApiKeyBearer")
# Same cookie as ragger.auth.session (not imported from there: it would be circular).
SESSION_COOKIE = "ragger_session"

_STATUS = {
    "invalid_key": 401,
    "revoked": 401,
    "insufficient_scope": 403,
    "rate_limited": 429,
}


PERSONAL_GROUP_PREFIX = "user:"


def personal_group(user_id: str) -> str:
    """ACL scope of a user's private catalog (POST /v1/documents target=owner).

    Group ids are UUIDs or [a-z0-9-] slugs, so the colon prefix cannot collide with a
    real group; only that user's session principal carries it."""
    return f"{PERSONAL_GROUP_PREFIX}{user_id}"


def session_principal(request: Request) -> Principal | None:
    """AUTH-05: ACL principal of a logged-in user, groups from their memberships.

    Only for a real user session (cookie `ragger_session`); the dev admin secret is not
    an account and has no memberships. Without api_keys the app is in open local mode,
    where there is no per-user ACL to apply."""
    if getattr(request.app.state, "api_keys", None) is None:
        return None
    store: UserStore | None = getattr(request.app.state, "user_store", None)
    token = request.cookies.get(SESSION_COOKIE)
    user = store.user_for_session(token) if store is not None and token else None
    if store is None or user is None:
        return None
    return Principal(
        kind="user",
        id=user.id,
        owner_id=None,
        group_ids=frozenset(store.user_group_ids(user.id)) | {personal_group(user.id)},
        scopes=frozenset({"read", "write"}),
    )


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
        if credentials is None:
            session = session_principal(request)
            if session is not None:
                if scope not in session.scopes:
                    raise HTTPException(
                        status_code=403,
                        detail={
                            "error": "insufficient_scope",
                            "detail": "insufficient_scope",
                        },
                    )
                return session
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
