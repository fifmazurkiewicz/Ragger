"""Interim admin session gate (AUTH-02). Matches docs/api/admin.openapi.yaml."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Request, Security
from fastapi.security import APIKeyCookie

from ragger.api.errors import api_error

session_cookie = APIKeyCookie(
    name="ragger_session",
    auto_error=False,
    scheme_name="session",
)


def require_admin_session(
    request: Request,
    cookie: Annotated[str | None, Security(session_cookie)] = None,
) -> None:
    secret: str = getattr(request.app.state, "admin_session_secret", "") or ""
    if not secret or cookie is None:
        raise api_error(401, "unauthorized")
    if not hmac.compare_digest(cookie, secret):
        raise api_error(401, "unauthorized")
