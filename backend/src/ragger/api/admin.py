"""Admin HTTP API: groups, applications, keys (docs/api/admin.openapi.yaml)."""

from __future__ import annotations

import re
import sqlite3
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ragger.api.deps import app_state
from ragger.api.errors import api_error
from ragger.api.groups import delete_group_cascade
from ragger.app_state import AppState
from ragger.auth.keys import ApiKeyService, IssuedKey, KeyInfo
from ragger.auth.session import require_admin_session
from ragger.db.prompts import EDITABLE_PROMPTS, PromptOverrideStore
from ragger.db.store import _iso as iso_now
from ragger.db.store import utc_now
from ragger.prompt_loader import PromptLoader, repo_prompts_dir

router = APIRouter(
    prefix="/v1/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin_session)],
)

KEY_ID_PATTERN = re.compile(r"^[0-9a-f]{16}$")
Scope = Literal["read", "write", "groups", "logs", "analyze_reindex"]


def _api_keys(request: Request) -> ApiKeyService:
    service: ApiKeyService | None = getattr(request.app.state, "api_keys", None)
    if service is None:
        raise api_error(503, "auth_unavailable")
    return service


def _prompt_overrides(request: Request) -> PromptOverrideStore:
    store: PromptOverrideStore | None = getattr(
        request.app.state, "prompt_overrides", None
    )
    if store is None:
        raise api_error(503, "prompts_unavailable")
    return store


def _prompt_loader(request: Request) -> PromptLoader | None:
    return getattr(request.app.state, "prompt_loader", None)


class GroupOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    group_id: str
    name: str
    created_at: str


class GroupList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[GroupOut]


class GroupCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)


class ApplicationOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    app_name: str
    groups: list[GroupOut]
    active_keys: int = Field(ge=0)


class ApplicationList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[ApplicationOut]


class KeyOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key_id: str
    app_name: str
    group_ids: list[str]
    scopes: list[Scope]
    rate_limit_per_minute: int
    created_at: str
    revoked_at: str | None
    rotated_from: str | None = None
    expires_at: str | None = None

    @field_validator("group_ids")
    @classmethod
    def non_empty_groups(cls, values: list[str]) -> list[str]:
        if not values:
            raise ValueError("group_ids required")
        return values


class KeyList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[KeyOut]


class KeyCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    app_name: str = Field(min_length=1, max_length=80)
    group_ids: list[str] = Field(min_length=1)
    scopes: list[Scope] = Field(default=["read"], min_length=1)
    rate_limit_per_minute: int = Field(default=60, ge=1)
    # Key lifetime: after this instant the key is rejected like a revoked one.
    expires_at: datetime | None = None

    @field_validator("expires_at")
    @classmethod
    def aware_expiry(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("expires_at needs a timezone")
        return value

    @field_validator("group_ids")
    @classmethod
    def unique_groups(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("duplicate groups")
        return values


class IssuedKeyOut(KeyOut):
    key: str = Field(min_length=16)


class KeyGroupsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    group_ids: list[str] = Field(min_length=1)

    @field_validator("group_ids")
    @classmethod
    def unique_groups(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("duplicate groups")
        return values


class RotateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    grace_seconds: int | None = Field(default=None, ge=0, le=86400)


def _expires_at(info: KeyInfo) -> str | None:
    """Effective end of the key: its own expiry, else a scheduled (grace) revocation."""
    if info.expires_at is not None:
        return info.expires_at
    if info.revoked_at is None:
        return None
    now = iso_now(utc_now())
    if info.revoked_at > now:
        return info.revoked_at
    return None


def _key_out(info: KeyInfo) -> KeyOut:
    return KeyOut(
        key_id=info.key_id,
        app_name=info.app_name,
        group_ids=list(info.group_ids),
        scopes=list(info.scopes),  # type: ignore[arg-type]
        rate_limit_per_minute=info.rate_limit_per_minute,
        created_at=info.created_at,
        revoked_at=info.revoked_at,
        rotated_from=info.rotated_from,
        expires_at=_expires_at(info),
    )


def _issued_out(issued: IssuedKey, info: KeyInfo) -> IssuedKeyOut:
    base = _key_out(info).model_dump()
    base["key"] = issued.key
    return IssuedKeyOut.model_validate(base)


@router.get("/groups")
def list_groups(request: Request) -> GroupList:
    service = _api_keys(request)
    return GroupList(
        items=[
            GroupOut(group_id=g, name=n, created_at=c)
            for g, n, c in service.list_group_rows()
        ]
    )


@router.post("/groups", status_code=201)
def create_group(body: GroupCreate, request: Request) -> GroupOut:
    service = _api_keys(request)
    try:
        group_id = service.create_group(body.name.strip(), actor="admin")
    except sqlite3.IntegrityError:
        raise api_error(409, "group_exists") from None
    row = service.get_group_row(group_id)
    assert row is not None
    return GroupOut(group_id=row[0], name=row[1], created_at=row[2])


@router.delete("/groups/{group_id}", status_code=204)
async def delete_group(
    group_id: str,
    request: Request,
    state: Annotated[AppState, Depends(app_state)],
) -> Response:
    if not await delete_group_cascade(
        _api_keys(request), state, group_id, actor="admin"
    ):
        raise api_error(404, "group_not_found")
    return Response(status_code=204)


@router.get("/applications")
def list_applications(request: Request) -> ApplicationList:
    service = _api_keys(request)
    groups_by_id = {
        g: GroupOut(group_id=g, name=n, created_at=c)
        for g, n, c in service.list_group_rows()
    }
    items: list[ApplicationOut] = []
    for app_name, active_keys, group_ids in service.list_applications_admin():
        items.append(
            ApplicationOut(
                app_name=app_name,
                groups=[groups_by_id[g] for g in group_ids if g in groups_by_id],
                active_keys=active_keys,
            )
        )
    return ApplicationList(items=items)


@router.get("/keys")
def list_keys(request: Request) -> KeyList:
    service = _api_keys(request)
    return KeyList(items=[_key_out(k) for k in service.list_keys()])


@router.post("/keys", status_code=201)
def create_key(body: KeyCreateIn, request: Request) -> IssuedKeyOut:
    service = _api_keys(request)
    unknown = service.unknown_group_ids(body.group_ids)
    if unknown:
        raise api_error(404, "unknown_group")
    try:
        issued = service.create_key(
            app_name=body.app_name.strip(),
            group_ids=body.group_ids,
            scopes=list(body.scopes),
            rate_limit_per_minute=body.rate_limit_per_minute,
            expires_at=(
                iso_now(body.expires_at.astimezone(UTC)) if body.expires_at else None
            ),
            actor="admin",
        )
    except ValueError:
        raise api_error(422, "invalid_request") from None
    info = service.get_key(issued.key_id)
    assert info is not None
    return _issued_out(issued, info)


@router.put("/keys/{key_id}/groups")
def set_key_groups(key_id: str, body: KeyGroupsIn, request: Request) -> KeyOut:
    service = _api_keys(request)
    if not KEY_ID_PATTERN.fullmatch(key_id):
        raise api_error(404, "unknown_key")
    try:
        info = service.set_key_groups(key_id, body.group_ids, actor="admin")
    except LookupError as exc:
        if str(exc) == "unknown key":
            raise api_error(404, "unknown_key") from None
        raise api_error(404, "unknown_group") from None
    except RuntimeError:
        raise api_error(409, "key_revoked") from None
    except ValueError:
        raise api_error(422, "invalid_request") from None
    return _key_out(info)


@router.post("/keys/{key_id}/rotate", status_code=201)
def rotate_key(
    key_id: str, request: Request, body: RotateIn | None = None
) -> IssuedKeyOut:
    service = _api_keys(request)
    if not KEY_ID_PATTERN.fullmatch(key_id):
        raise api_error(404, "unknown_key")
    existing = service.get_key(key_id)
    if existing is None:
        raise api_error(404, "unknown_key")
    if existing.revoked_at is not None and existing.revoked_at <= iso_now(utc_now()):
        raise api_error(409, "key_revoked")
    grace = request.app.state.api_key_rotation_grace_seconds
    if body is not None and body.grace_seconds is not None:
        grace = body.grace_seconds
    issued = service.rotate_key(key_id, grace_seconds=grace, actor="admin")
    if issued is None:
        raise api_error(409, "key_revoked")
    info = service.get_key(issued.key_id)
    assert info is not None
    return _issued_out(issued, info)


@router.post("/keys/{key_id}/revoke", status_code=204)
def revoke_key(key_id: str, request: Request) -> None:
    service = _api_keys(request)
    if not KEY_ID_PATTERN.fullmatch(key_id):
        raise api_error(404, "unknown_key")
    if service.get_key(key_id) is None:
        raise api_error(404, "unknown_key")
    service.revoke_key(key_id, actor="admin")


class AuditEventOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int
    at: str
    event: Literal["key_created", "key_rotated", "key_revoked", "key_groups_changed"]
    key_id: str
    app_name: str
    actor: str
    detail: dict[str, object]


class AuditList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[AuditEventOut]


@router.get("/audit")
def list_audit(
    request: Request, app_name: str | None = None, limit: int = 100
) -> AuditList:
    """Key lifecycle trail, newest first; never contains key material."""
    service = _api_keys(request)
    return AuditList(
        items=[
            AuditEventOut.model_validate(e) for e in service.list_audit(app_name, limit)
        ]
    )


class PromptOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    body: str
    default_body: str
    overridden: bool
    updated_at: str | None = None


class PromptList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[PromptOut]


class PromptPutIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=1)


def _default_prompt_body(name: str) -> str:
    path = repo_prompts_dir() / f"{name}.md"
    return path.read_text(encoding="utf-8").strip()


def _prompt_out(store: PromptOverrideStore, name: str) -> PromptOut:
    default_body = _default_prompt_body(name)
    row = store.get_row(name)
    if row is not None:
        body, updated = row
        return PromptOut(
            name=name,
            body=body,
            default_body=default_body,
            overridden=True,
            updated_at=updated,
        )
    return PromptOut(
        name=name,
        body=default_body,
        default_body=default_body,
        overridden=False,
        updated_at=None,
    )


@router.get("/prompts")
def list_prompts(request: Request) -> PromptList:
    store = _prompt_overrides(request)
    return PromptList(items=[_prompt_out(store, name) for name in EDITABLE_PROMPTS])


@router.get("/prompts/{name}")
def get_prompt(name: str, request: Request) -> PromptOut:
    if name not in EDITABLE_PROMPTS:
        raise api_error(404, "unknown_prompt")
    return _prompt_out(_prompt_overrides(request), name)


@router.put("/prompts/{name}")
def put_prompt(name: str, body: PromptPutIn, request: Request) -> PromptOut:
    if name not in EDITABLE_PROMPTS:
        raise api_error(404, "unknown_prompt")
    store = _prompt_overrides(request)
    try:
        store.put(name, body.body)
    except ValueError:
        raise api_error(422, "invalid_request") from None
    loader = _prompt_loader(request)
    if loader is not None:
        loader.invalidate(name)
    return _prompt_out(store, name)


@router.delete("/prompts/{name}", status_code=204)
def reset_prompt(name: str, request: Request) -> None:
    if name not in EDITABLE_PROMPTS:
        raise api_error(404, "unknown_prompt")
    store = _prompt_overrides(request)
    store.delete(name)
    loader = _prompt_loader(request)
    if loader is not None:
        loader.invalidate(name)
