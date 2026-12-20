"""Session gates (AUTH-02). Matches docs/api/admin.openapi.yaml.

Cookie `ragger_session` is either a user-session token (real accounts, `/v1/auth/*`)
or, as a dev fallback, the exact `admin_session_secret` (`/v1/admin/login`).
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from typing import Annotated

from fastapi import Request, Security
from fastapi.security import APIKeyCookie

from ragger.api.errors import api_error
from ragger.auth.cookies import clear_stale_session_headers
from ragger.db.users import User, UserStore

session_cookie = APIKeyCookie(
    name="ragger_session",
    auto_error=False,
    scheme_name="session",
)


@dataclass(frozen=True)
class SessionUser:
    user: User
    token: str


def user_store(request: Request) -> UserStore | None:
    return getattr(request.app.state, "user_store", None)


def require_user_session(
    request: Request,
    cookie: Annotated[str | None, Security(session_cookie)] = None,
) -> SessionUser:
    store = user_store(request)
    if store is None:
        raise api_error(503, "auth_not_configured")
    user = store.user_for_session(cookie) if cookie else None
    if user is None or cookie is None:
        if cookie is not None:
            raise api_error(
                401,
                "invalid_session",
                "invalid_session",
                headers=clear_stale_session_headers(),
            )
        raise api_error(401, "unauthorized")
    return SessionUser(user, cookie)


def require_admin_session(
    request: Request,
    cookie: Annotated[str | None, Security(session_cookie)] = None,
) -> None:
    if cookie is None:
        raise api_error(401, "unauthorized")
    secret: str = getattr(request.app.state, "admin_session_secret", "") or ""
    if secret and hmac.compare_digest(cookie.encode(), secret.encode()):
        return
    store = user_store(request)
    user = store.user_for_session(cookie) if store is not None else None
    if user is None:
        raise api_error(
            401,
            "invalid_session",
            "invalid_session",
            headers=clear_stale_session_headers(),
        )
    if user.role != "admin":
        raise api_error(403, "forbidden")
