"""Logowanie admina: ADMIN_LOGIN + ADMIN_PASSWORD → cookie ragger_session."""

from __future__ import annotations

import hmac
import secrets

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ragger.api.errors import api_error

router = APIRouter(prefix="/v1/admin", tags=["admin-auth"])


class AdminLoginBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    login: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


@router.post("/login")
def admin_login(
    body: AdminLoginBody, request: Request, response: Response
) -> dict[str, str]:
    expected_login = getattr(request.app.state, "admin_login", "") or ""
    expected_password = getattr(request.app.state, "admin_password", "") or ""
    session_secret = getattr(request.app.state, "admin_session_secret", "") or ""

    if not expected_login or not expected_password or not session_secret:
        raise api_error(503, "admin_not_configured")

    login_ok = hmac.compare_digest(body.login.strip(), expected_login)
    # wyrównanie czasu gdy login zły
    probe = expected_password if login_ok else secrets.token_urlsafe(32)
    password_ok = hmac.compare_digest(body.password, probe) and login_ok
    if not password_ok:
        raise api_error(401, "unauthorized")

    response.set_cookie(
        key="ragger_session",
        value=session_secret,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return {"status": "ok"}


@router.post("/logout")
def admin_logout(response: Response) -> dict[str, str]:
    response.delete_cookie("ragger_session", path="/")
    return {"status": "ok"}
