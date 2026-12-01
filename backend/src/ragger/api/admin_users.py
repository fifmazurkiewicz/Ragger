"""Admin HTTP API: user accounts and password reset (AUTH-03).

Same gate as the rest of `/v1/admin/*`: an admin session (user with role `admin`).
Passwords and hashes are never returned.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ragger.api.errors import api_error
from ragger.auth.session import require_admin_session, user_store
from ragger.db.users import (
    MAX_PASSWORD_LEN,
    MIN_PASSWORD_LEN,
    LoginTaken,
    UnknownGroup,
    UnknownUser,
    User,
    UserStore,
)

router = APIRouter(
    prefix="/v1/admin/users",
    tags=["admin"],
    dependencies=[Depends(require_admin_session)],
)


class AdminUserOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    login: str
    role: Literal["admin", "user"]


class AdminUserList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[AdminUserOut]


class AdminUserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    login: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=MIN_PASSWORD_LEN, max_length=MAX_PASSWORD_LEN)
    role: Literal["admin", "user"] = "user"


class AdminPasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_password: str = Field(min_length=MIN_PASSWORD_LEN, max_length=MAX_PASSWORD_LEN)


def _store(request: Request) -> UserStore:
    store = user_store(request)
    if store is None:
        raise api_error(503, "auth_not_configured")
    return store


def _out(user: User) -> AdminUserOut:
    return AdminUserOut(id=user.id, login=user.login, role=user.role)  # type: ignore[arg-type]


@router.get("")
def list_users(request: Request) -> AdminUserList:
    return AdminUserList(items=[_out(u) for u in _store(request).list_users()])


@router.post("", status_code=201)
def create_user(body: AdminUserCreate, request: Request) -> AdminUserOut:
    store = _store(request)
    try:
        user = store.create_user(body.login, body.password, body.role)
    except LoginTaken:
        raise api_error(409, "login_taken") from None
    except ValueError:
        raise api_error(422, "invalid_request") from None
    return _out(user)


@router.post("/{user_id}/password")
def reset_password(
    user_id: str, body: AdminPasswordReset, request: Request
) -> dict[str, str]:
    """Reset without the current password; revokes every session of that user."""
    store = _store(request)
    try:
        found = store.set_password_by_id(user_id, body.new_password)
    except ValueError:
        raise api_error(422, "invalid_request") from None
    if not found:
        raise api_error(404, "unknown_user")
    return {"status": "ok"}


members_router = APIRouter(
    prefix="/v1/admin/groups",
    tags=["admin"],
    dependencies=[Depends(require_admin_session)],
)


@members_router.get("/{group_id}/members")
def list_group_members(group_id: str, request: Request) -> AdminUserList:
    try:
        members = _store(request).list_members(group_id)
    except UnknownGroup:
        raise api_error(404, "unknown_group") from None
    return AdminUserList(items=[_out(u) for u in members])


@members_router.put("/{group_id}/members/{user_id}", status_code=204)
def add_group_member(group_id: str, user_id: str, request: Request) -> Response:
    """Idempotent: adding an existing member is also 204."""
    try:
        _store(request).add_member(group_id, user_id)
    except UnknownGroup:
        raise api_error(404, "unknown_group") from None
    except UnknownUser:
        raise api_error(404, "unknown_user") from None
    return Response(status_code=204)


@members_router.delete("/{group_id}/members/{user_id}", status_code=204)
def remove_group_member(group_id: str, user_id: str, request: Request) -> Response:
    """Idempotent: removing a non-member is also 204."""
    try:
        _store(request).remove_member(group_id, user_id)
    except UnknownGroup:
        raise api_error(404, "unknown_group") from None
    return Response(status_code=204)
