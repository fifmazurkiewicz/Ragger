# ruff: noqa: E501
"""D-148: API sesji „Analizuj i reindeksuj” — zakres grupy i pojedynczego dokumentu.

Kontrakt: docs/api/analyze-reindex.openapi.yaml. Oba zakresy używają tych samych handlerów
(`_register`); różni je tylko rozwiązanie kontekstu (grupa albo dokument jej grupy).
"""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from ragger.analyze_reindex.service import AnalyzeReindexService, SessionError
from ragger.api.errors import api_error
from ragger.auth.deps import require_api_key_if_configured
from ragger.auth.keys import ApiKeyService, Principal

group_router = APIRouter(
    prefix="/v1/groups/{group_id}/analyze-reindex", tags=["analyze-reindex"]
)
document_router = APIRouter(
    prefix="/v1/documents/{doc_id}/analyze-reindex", tags=["analyze-reindex"]
)
_auth = require_api_key_if_configured("analyze_reindex")
Caller = Annotated[Principal, Depends(_auth)]
TERMINAL = ("published", "rolled_back", "failed", "cancelled")


class CreateSession(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_cost_usd: float = Field(gt=0)
    model: str | None = Field(default=None, max_length=120)
    verifier_model: str | None = Field(default=None, max_length=120)


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_id: str = Field(max_length=80)
    value: str | bool | list[str]


class PostMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str | None = Field(default=None, max_length=8000)
    answers: list[Answer] = Field(default_factory=list, max_length=50)
    request_plan: bool = False


class ApprovePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_id: str
    confirm_cost_usd: float = Field(ge=0)


class PatchItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_revision: int | None = Field(default=None, ge=1)
    status: Literal["accepted", "rejected", "pending"] | None = None
    text: str | None = Field(default=None, max_length=20000)
    comment: str | None = Field(default=None, min_length=1, max_length=2000)


class BulkItems(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_ids: list[str] = Field(min_length=1, max_length=500)
    status: Literal["accepted", "rejected"]
    include_flagged: bool = False
    base_revisions: dict[str, int] | None = None


class PublishBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: Literal[True]


@dataclass(frozen=True)
class Ctx:
    svc: AnalyzeReindexService
    group_id: str
    doc_id: str | None


def _svc(request: Request) -> AnalyzeReindexService:
    svc: AnalyzeReindexService | None = getattr(
        request.app.state, "analyze_reindex", None
    )
    if svc is None:
        raise api_error(404, "feature_disabled")
    return svc


def _keys(request: Request) -> ApiKeyService | None:
    keys: ApiKeyService | None = getattr(request.app.state, "api_keys", None)
    return keys


def group_ctx(group_id: str, request: Request, principal: Caller) -> Ctx:
    """Właściciel/admin grupy: klucz z przypiętą grupą (scope `analyze_reindex`) albo admin. Cudza grupa = 404."""
    svc = _svc(request)
    keys = _keys(request)
    if principal.kind == "api_key":
        if keys is None or not keys.key_has_group(principal.id, group_id):
            raise api_error(404, "group_not_found")
    elif principal.kind in ("admin", "local"):
        known = (
            keys.get_group_row(group_id) is not None
            if keys is not None
            else bool(svc.store.group_documents(group_id))
        )
        if not known:
            raise api_error(404, "group_not_found")
    else:
        raise api_error(403, "forbidden")
    return Ctx(svc, group_id, None)


def doc_ctx(doc_id: str, request: Request, principal: Caller) -> Ctx:
    """Dokument rozwiązuje się do grupy wywołującego; dokument spoza jego grup = 404 (bez ujawniania)."""
    svc = _svc(request)
    keys = _keys(request)
    info = svc.store.document_info(doc_id)
    if info is None:
        raise api_error(404, "document_not_found")
    if principal.kind == "api_key":
        mine = [
            g
            for g in info["group_ids"]
            if keys is not None and keys.key_has_group(principal.id, g)
        ]
        if not mine:
            raise api_error(404, "document_not_found")
        return Ctx(svc, mine[0], doc_id)
    if principal.kind in ("admin", "local"):
        if not info["group_ids"]:
            raise api_error(404, "document_not_found")
        return Ctx(svc, info["group_ids"][0], doc_id)
    raise api_error(403, "forbidden")


def _session(ctx: Ctx, sid: str) -> dict[str, Any]:
    sess = ctx.svc.store.get_session(sid)
    if sess is None or sess["group_id"] != ctx.group_id or sess["doc_id"] != ctx.doc_id:
        raise api_error(404, "session_not_found")
    return sess


def _wrap(exc: SessionError) -> HTTPException:
    return api_error(exc.status, exc.code, exc.detail)


def _register(router: APIRouter, ctx_dep: Callable[..., Ctx]) -> None:
    Context = Annotated[Ctx, Depends(ctx_dep)]  # noqa: N806

    @router.post("/sessions", status_code=202)
    async def create_session(
        body: CreateSession, ctx: Context, principal: Caller
    ) -> dict[str, Any]:
        try:
            return await ctx.svc.create(
                group_id=ctx.group_id,
                doc_id=ctx.doc_id,
                created_by=principal.id,
                max_cost_usd=body.max_cost_usd,
                model=body.model,
                verifier_model=body.verifier_model,
            )
        except SessionError as exc:
            raise _wrap(exc) from None

    @router.get("/sessions")
    def list_sessions(
        ctx: Context,
        state: str | None = None,
        cursor: str | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
    ) -> dict[str, Any]:
        offset = int(cursor) if cursor and cursor.isdigit() else 0
        rows = ctx.svc.store.list_sessions(
            ctx.group_id, state, limit + 1, offset, ctx.doc_id
        )
        return {
            "items": [ctx.svc.view(r) for r in rows[:limit]],
            "next_cursor": str(offset + limit) if len(rows) > limit else None,
        }

    @router.get("/sessions/{session_id}")
    def get_session(session_id: str, ctx: Context) -> dict[str, Any]:
        return ctx.svc.view(_session(ctx, session_id))

    @router.delete("/sessions/{session_id}")
    async def cancel_session(session_id: str, ctx: Context) -> dict[str, Any]:
        _session(ctx, session_id)
        try:
            return await ctx.svc.cancel(session_id)
        except SessionError as exc:
            raise _wrap(exc) from None

    @router.get("/sessions/{session_id}/messages")
    def list_messages(session_id: str, ctx: Context) -> dict[str, Any]:
        _session(ctx, session_id)
        return {"items": ctx.svc.store.list_messages(session_id)}

    @router.post("/sessions/{session_id}/messages", status_code=202)
    async def post_message(
        session_id: str, body: PostMessage, ctx: Context, principal: Caller
    ) -> dict[str, Any]:
        _session(ctx, session_id)
        try:
            session, message = ctx.svc.post_message(
                session_id,
                by=principal.id,
                content=body.content,
                answers=[a.model_dump() for a in body.answers],
                request_plan=body.request_plan,
            )
        except SessionError as exc:
            raise _wrap(exc) from None
        return {"session": session, "message": message}

    @router.get("/sessions/{session_id}/plan")
    def get_plan(session_id: str, ctx: Context) -> dict[str, Any]:
        _session(ctx, session_id)
        plan = ctx.svc.store.current_plan(session_id)
        if plan is None:
            raise api_error(404, "plan_not_ready")
        return plan

    @router.post("/sessions/{session_id}/plan/approve", status_code=202)
    async def approve_plan(
        session_id: str, body: ApprovePlan, ctx: Context, principal: Caller
    ) -> dict[str, Any]:
        _session(ctx, session_id)
        try:
            return ctx.svc.approve(
                session_id,
                by=principal.id,
                plan_id=body.plan_id,
                confirm_cost_usd=body.confirm_cost_usd,
            )
        except SessionError as exc:
            raise _wrap(exc) from None

    @router.get("/sessions/{session_id}/items")
    def list_items(
        session_id: str,
        ctx: Context,
        status: Literal["pending", "accepted", "rejected", "regenerating"]
        | None = None,
        flagged: bool | None = None,
        product: str | None = None,
        doc_id: str | None = None,
        cursor: str | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ) -> dict[str, Any]:
        _session(ctx, session_id)
        offset = int(cursor) if cursor and cursor.isdigit() else 0
        store = ctx.svc.store
        last_seq = store.last_seq(
            session_id
        )  # przed odczytem: snapshot nie może wyprzedzić `last_seq`
        rows = store.list_items(
            session_id,
            status=status,
            flagged=flagged,
            product=product,
            doc_id=doc_id,
            limit=limit + 1,
            offset=offset,
        )
        return {
            "items": [ctx.svc.item_view(r) for r in rows[:limit]],
            "next_cursor": str(offset + limit) if len(rows) > limit else None,
            "counts": store.item_counts(session_id),
            "last_seq": last_seq,
        }

    @router.post("/sessions/{session_id}/items/bulk")
    def bulk_items(
        session_id: str, body: BulkItems, ctx: Context, principal: Caller
    ) -> dict[str, Any]:
        _session(ctx, session_id)
        try:
            return ctx.svc.bulk_status(
                session_id,
                body.item_ids,
                status=body.status,
                include_flagged=body.include_flagged,
                base_revisions=body.base_revisions,
            )
        except SessionError as exc:
            raise _wrap(exc) from None

    @router.patch("/sessions/{session_id}/items/{item_id}")
    async def patch_item(
        session_id: str, item_id: str, body: PatchItem, ctx: Context, principal: Caller
    ) -> JSONResponse:
        _session(ctx, session_id)
        try:
            code, item = await ctx.svc.patch_item(
                session_id,
                item_id,
                by=principal.id,
                status=body.status,
                text=body.text,
                comment=body.comment,
                base_revision=body.base_revision,
            )
        except SessionError as exc:
            raise _wrap(exc) from None
        return JSONResponse(item, status_code=code)

    @router.post("/sessions/{session_id}/items/{item_id}/undo")
    async def undo_item(
        session_id: str, item_id: str, ctx: Context, principal: Caller
    ) -> dict[str, Any]:
        _session(ctx, session_id)
        try:
            return await ctx.svc.undo(session_id, item_id, by=principal.id)
        except SessionError as exc:
            raise _wrap(exc) from None

    @router.post("/sessions/{session_id}/publish")
    async def publish(
        session_id: str, body: PublishBody, ctx: Context, principal: Caller
    ) -> dict[str, Any]:
        _session(ctx, session_id)
        try:
            return await ctx.svc.publish(session_id, by=principal.id)
        except SessionError as exc:
            raise _wrap(exc) from None

    @router.post("/sessions/{session_id}/rollback")
    async def rollback(
        session_id: str, ctx: Context, principal: Caller
    ) -> dict[str, Any]:
        _session(ctx, session_id)
        try:
            return await ctx.svc.rollback(session_id, by=principal.id)
        except SessionError as exc:
            raise _wrap(exc) from None

    @router.get("/sessions/{session_id}/events")
    async def events(
        session_id: str,
        request: Request,
        ctx: Context,
        after_seq: Annotated[int | None, Query(ge=0)] = None,
    ) -> StreamingResponse:
        _session(ctx, session_id)
        svc = ctx.svc
        header = request.headers.get("last-event-id", "")
        cursor = (
            after_seq
            if after_seq is not None
            else int(header)
            if header.isdigit()
            else 0
        )

        def frame(name: str, data: object, event_id: int | None = None) -> str:
            ident = f"id: {event_id}\n" if event_id is not None else ""
            return f"{ident}event: {name}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"

        async def stream() -> AsyncIterator[str]:
            nonlocal cursor
            last: tuple[Any, ...] = ()
            seen_messages = len(svc.store.list_messages(session_id)) if cursor else 0
            idle = 0
            while True:
                sess = svc.store.get_session(session_id)
                if sess is None:
                    return
                snap = (sess["state"], sess["updated_at"])
                if snap != last:
                    view = svc.view(sess)
                    yield frame("state", view)
                    yield frame("cost", view["cost"])
                    if view["progress"]:
                        yield frame("progress", view["progress"])
                    last = snap
                messages = svc.store.list_messages(session_id)
                for m in messages[seen_messages:]:
                    yield frame("message", m)
                seen_messages = len(messages)
                changes = svc.store.list_changes(session_id, cursor)
                for c in changes:
                    yield frame("change", c, c["seq"])
                    cursor = c["seq"]
                if not changes:
                    idle += 1
                    if idle % 15 == 0:
                        yield ": keepalive\n\n"
                else:
                    idle = 0
                done = sess["state"] in TERMINAL and not changes
                if done or await request.is_disconnected():
                    return
                await asyncio.sleep(1.0)

        return StreamingResponse(stream(), media_type="text/event-stream")


_register(group_router, group_ctx)
_register(document_router, doc_ctx)
router = group_router  # zgodność importu
