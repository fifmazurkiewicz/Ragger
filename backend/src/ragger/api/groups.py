"""API-key group management for service applications."""

from __future__ import annotations

import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ragger.api.deps import app_state
from ragger.api.errors import api_error
from ragger.app_state import AppState
from ragger.auth.deps import require_api_key
from ragger.auth.keys import ApiKeyService, Principal
from ragger.contracts.index import IndexingError
from ragger.ingest.trash import purge_group_documents

router = APIRouter(prefix="/v1", tags=["groups"])
GroupsPrincipal = Annotated[Principal, Depends(require_api_key("groups"))]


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
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=80)
    name: str = Field(min_length=1, max_length=80)


def _service(request: Request) -> ApiKeyService:
    service: ApiKeyService | None = getattr(request.app.state, "api_keys", None)
    if service is None:
        raise api_error(503, "auth_unavailable")
    return service


def _out(row: tuple[str, str, str]) -> GroupOut:
    return GroupOut(group_id=row[0], name=row[1], created_at=row[2])


async def delete_group_cascade(
    service: ApiKeyService,
    state: AppState,
    group_id: str,
    *,
    actor: str,
    key_id: str | None = None,
) -> bool:
    if service.get_group_row(group_id) is None:
        return False
    try:
        await purge_group_documents(state, group_id)
    except IndexingError:
        raise api_error(503, "index_unavailable") from None
    return service.delete_group(group_id, actor=actor, key_id=key_id)


@router.get("/groups")
def list_groups(
    principal: GroupsPrincipal,
    request: Request,
) -> GroupList:
    rows = _service(request).list_group_rows_for_key(principal.id)
    return GroupList(items=[_out(row) for row in rows])


@router.post("/groups", status_code=201)
def create_group(
    body: GroupCreate,
    principal: GroupsPrincipal,
    request: Request,
) -> GroupOut:
    service = _service(request)
    try:
        group_id = service.create_group_for_key(
            principal.id, body.name.strip(), slug=body.slug
        )
    except sqlite3.IntegrityError:
        raise api_error(409, "group_exists") from None
    except OverflowError:
        raise api_error(409, "group_limit_exceeded") from None
    row = service.get_group_row(group_id)
    assert row is not None
    return _out(row)


@router.delete("/groups/{group_id}", status_code=204)
async def delete_group(
    group_id: str,
    principal: GroupsPrincipal,
    request: Request,
    state: Annotated[AppState, Depends(app_state)],
) -> Response:
    service = _service(request)
    if not service.key_has_group(principal.id, group_id):
        raise api_error(404, "group_not_found")
    if not await delete_group_cascade(
        service, state, group_id, actor=principal.id, key_id=principal.id
    ):
        raise api_error(404, "group_not_found")
    return Response(status_code=204)
