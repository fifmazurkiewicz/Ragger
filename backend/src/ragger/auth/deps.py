"""Server-side Bearer authentication; never accepts request-body identity."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated
from uuid import uuid4

from fastapi import HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ragger.auth.acl import session_groups
from ragger.auth.cookies import (
    SESSION_COOKIE,
    clear_stale_session_headers,
    is_admin_session,
)
from ragger.auth.keys import ApiKeyService, AuthError, Principal, Scope
from ragger.db.store import LOCAL_OWNER
from ragger.db.users import UserStore
from ragger.logs import set_log_context

bearer = HTTPBearer(auto_error=False, scheme_name="ApiKeyBearer")
_STATUS = {
    "invalid_key": 401,
    "revoked": 401,
    "expired": 401,
    "insufficient_scope": 403,
    "rate_limited": 429,
    "budget_exceeded": 429,
}


def session_principal(request: Request, scope: Scope = "read") -> Principal | None:
    """AUTH-05: ACL principal of a logged-in user, groups from their memberships.

    Only for a real user session (cookie `ragger_session`); the dev admin secret is not
    an account and has no memberships. Without api_keys the app is in open local mode,
    where there is no per-user ACL to apply.

    D-150: an account with role `admin` reads with every group. Only for `read`: writes
    keep the memberships. `kind` stays `user` (conversations are keyed by it, and other
    users' private catalogs are not groups)."""
    if getattr(request.app.state, "api_keys", None) is None:
        return None
    token = request.cookies.get(SESSION_COOKIE)
    if is_admin_session(request, token):
        return Principal(
            kind="admin",
            id="admin",
            owner_id=None,
            group_ids=frozenset(),
            scopes=frozenset({"read", "write", "analyze_reindex"}),
        )
    store: UserStore | None = getattr(request.app.state, "user_store", None)
    user = store.user_for_session(token) if store is not None and token else None
    if store is None or user is None:
        return None
    if scope == "read" and user.role == "admin":
        memberships = [g for g, _, _ in request.app.state.api_keys.list_group_rows()]
    else:
        memberships = store.user_group_ids(user.id)
    return Principal(
        kind="user",
        id=user.id,
        owner_id=None,
        group_ids=session_groups(user.id, memberships),
        scopes=frozenset({"read", "write"}),
    )


def _auth_failure(exc: AuthError, *, stale_session: bool = False) -> HTTPException:
    """RG-ERROR-CONTRACT: unknown, revoked and expired keys look the same; every
    failure carries `trace_id` / `X-Trace-Id`, 429 also `Retry-After`."""
    code = (
        "invalid_api_key"
        if exc.code in ("invalid_key", "revoked", "expired")
        else exc.code
    )
    trace_id = uuid4().hex
    headers = {"X-Trace-Id": trace_id}
    if stale_session:
        code = "invalid_session"
        headers.update(clear_stale_session_headers())
    if exc.retry_after:
        headers["Retry-After"] = str(exc.retry_after)
    if _STATUS[exc.code] == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return HTTPException(
        status_code=_STATUS[exc.code],
        detail={"error": code, "detail": code, "trace_id": trace_id},
        headers=headers,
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
            principal = service.authenticate(key, scope, client)
        except AuthError as exc:
            raise _auth_failure(exc) from None
        set_log_context(app_name=principal.app_name)
        return principal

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
        session_token = request.cookies.get(SESSION_COOKIE)
        session = session_principal(request, scope)
        if credentials is None:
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
            principal = service.authenticate(key, scope, client)
        except AuthError as exc:
            raise _auth_failure(
                exc,
                stale_session=bool(session_token) and session is None,
            ) from None
        set_log_context(app_name=principal.app_name)
        return principal

    return dependency
