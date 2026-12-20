"""User accounts: login/logout, me, change own password (AUTH-02)."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Depends, Request, Response, Security
from fastapi.exceptions import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ragger.api.errors import api_error
from ragger.auth.cookies import is_admin_session
from ragger.auth.keys import ApiKeyService, AuthError, FailureLimiter
from ragger.auth.session import (
    SessionUser,
    require_user_session,
    session_cookie,
    user_store,
)
from ragger.db.users import (
    MAX_PASSWORD_LEN,
    MIN_PASSWORD_LEN,
    SESSION_TTL_SECONDS,
    User,
)

router = APIRouter(prefix="/v1/auth", tags=["auth"])
COOKIE = "ragger_session"


class LoginBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    login: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LEN)


class ChangePasswordBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=MAX_PASSWORD_LEN)
    new_password: str = Field(min_length=MIN_PASSWORD_LEN, max_length=MAX_PASSWORD_LEN)


class GroupBrief(BaseModel):
    model_config = ConfigDict(extra="forbid")
    group_id: str
    name: str


class UserOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    login: str
    role: str
    groups: list[GroupBrief] = Field(default_factory=list)
    access: Literal["full"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class LoginOut(BaseModel):
    status: str = "ok"
    user: UserOut


def _api_keys(request: Request) -> ApiKeyService | None:
    return getattr(request.app.state, "api_keys", None)


def _out(user: User, request: Request) -> UserOut:
    groups: list[GroupBrief] = []
    store = user_store(request)
    service = _api_keys(request)
    if store is not None and service is not None:
        by_id = {g: n for g, n, _ in service.list_group_rows()}
        if user.role == "admin":
            ids = sorted(by_id)
        else:
            ids = store.user_group_ids(user.id)
        groups = [GroupBrief(group_id=g, name=by_id.get(g, g)) for g in ids]
    return UserOut(id=user.id, login=user.login, role=user.role, groups=groups)


def _limiter(request: Request) -> FailureLimiter:
    limiter = getattr(request.app.state, "login_limiter", None)
    if limiter is None:
        limiter = FailureLimiter()
        request.app.state.login_limiter = limiter
    return limiter


@router.post("/login")
def login(body: LoginBody, request: Request, response: Response) -> LoginOut:
    store = user_store(request)
    if store is None:
        raise api_error(503, "auth_not_configured")
    limiter = _limiter(request)
    client = request.client.host if request.client else "unknown"
    try:
        limiter.check(client)
    except AuthError as exc:
        raise HTTPException(
            status_code=429,
            detail={"error": "rate_limited", "detail": "rate_limited"},
            headers={"Retry-After": str(exc.retry_after or 60)},
        ) from None
    user = store.authenticate(body.login, body.password)
    if user is None:
        limiter.record(client)
        raise api_error(401, "unauthorized")
    token = store.create_session(user.id)
    response.set_cookie(
        key=COOKIE,
        value=token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
        path="/",
    )
    return LoginOut(user=_out(user, request))


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    # Plain Cookie, not the security scheme: logout stays public and idempotent.
    cookie: Annotated[str | None, Cookie(alias=COOKIE)] = None,
) -> dict[str, str]:
    store = user_store(request)
    if store is not None and cookie:
        store.delete_session(cookie)
    response.delete_cookie(COOKIE, path="/")
    return {"status": "ok"}


@router.get("/me")
def me(
    request: Request,
    cookie: Annotated[str | None, Security(session_cookie)] = None,
) -> UserOut:
    if is_admin_session(request, cookie):
        return UserOut(id="admin", login="Administrator", role="admin", access="full")
    current = require_user_session(request, cookie)
    return _out(current.user, request)


@router.post("/change-password")
def change_password(
    body: ChangePasswordBody,
    request: Request,
    current: Annotated[SessionUser, Depends(require_user_session)],
) -> dict[str, str]:
    if body.new_password == body.current_password:
        raise api_error(422, "validation_error", "new password must differ")
    store = user_store(request)
    assert store is not None  # require_user_session already 503'd otherwise
    if not store.change_password(
        current.user.id,
        body.current_password,
        body.new_password,
        keep_token=current.token,
    ):
        raise api_error(403, "invalid_current_password")
    return {"status": "ok"}
