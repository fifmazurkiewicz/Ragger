"""POST search, one pipeline for JSON and bounded SSE (no replay)."""

import logging
import math
from collections.abc import AsyncIterator, Callable, Coroutine
from time import perf_counter
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, Query, Request, Response, Security
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.routing import APIRoute
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel

from ragger.auth.deps import bearer, require_api_key_if_configured, session_principal
from ragger.contracts.chunks import chunk_from_index_payload
from ragger.contracts.ingest import SecurityLog
from ragger.contracts.search import (
    DrexStage,
    Error,
    Fragment,
    SearchRequest,
    SearchResponse,
    Source,
    StageEvent,
    StagePos,
    Stages,
    TraceCandidate,
)
from ragger.db.store import LOCAL_OWNER
from ragger.drex import drex_trace, filter_with_drex
from ragger.langfuse_trace import emit_search_trace_input
from ragger.qdrant import Principal, Scope
from ragger.query_rewrite import OpenRouterQueryRewriter
from ragger.rerank import rerank_candidates
from ragger.search import SearchPipeline, fuse, stage_trace


class SearchRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def safe_validation(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError:
                # FastAPI's default errors echo input, which can contain credentials.
                return failure("invalid_request", uuid4().hex, 400)

        return safe_validation


router = APIRouter(prefix="/v1", tags=["search"], route_class=SearchRoute)


_read_key = require_api_key_if_configured("read")


def get_principal(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
) -> Principal:
    """Adapt the authenticated key, or (AUTH-05) a user session without a Bearer.

    A Bearer header always decides: a bad key is 401, it never falls back to the
    cookie. Local R0 when api_keys is not configured."""
    key = session_principal(request) if credentials is None else None
    if key is None:
        key = _read_key(request, credentials)
    if key.kind == "local":
        return Principal(
            owner_id=LOCAL_OWNER,
            group_ids=(),
            kind="local",
            id=LOCAL_OWNER,
        )
    return Principal(
        owner_id=None,
        group_ids=tuple(sorted(key.group_ids)),
        kind=key.kind,
        id=key.id,
    )


PrincipalDep = Annotated[Principal, Depends(get_principal)]


def response_media(accept: str) -> str | None:
    # Specific q=0 excludes a type even in the presence of a positive wildcard.
    offered = ("application/json", "text/event-stream")
    choices: list[tuple[float, int, int, str]] = []
    for preference, media in enumerate(offered):
        matches: list[tuple[int, float]] = []
        for item in accept.lower().split(","):
            kind, *params = item.strip().split(";")
            quality = 1.0
            try:
                for param in params:
                    name, _, value = param.strip().partition("=")
                    if name == "q":
                        quality = float(value)
                if not math.isfinite(quality) or not 0 <= quality <= 1:
                    continue
            except ValueError:
                continue
            if kind == media:
                matches.append((2, quality))
            elif kind == media.split("/")[0] + "/*":
                matches.append((1, quality))
            elif kind == "*/*":
                matches.append((0, quality))
        if matches:
            specificity, quality = max(matches)
            if quality > 0:
                choices.append((quality, specificity, -preference, media))
    return max(choices)[-1] if choices else None


def failure(code: str, trace_id: str, status: int) -> JSONResponse:
    return JSONResponse(
        Error(error=code, trace_id=trace_id).model_dump(),
        status_code=status,
        headers={"X-Trace-Id": trace_id},
    )


def validate_scope(
    body: SearchRequest, principal: Principal, trace_id: str
) -> Scope | JSONResponse | None:
    """Request scope -> `Scope`, or the failure response (403 `forbidden_group` for a
    group the caller does not hold, 400 `invalid_scope`). Shared by /v1/search and
    /v1/answer so that a gated (clarify/refuse) question is validated like any other."""
    if body.scope is None:
        return None
    groups = body.scope.group_ids
    for group in groups or []:
        if group not in principal.group_ids:
            record = SecurityLog(
                event="forbidden_group",
                principal_kind=principal.kind
                if principal.kind == "api_key"
                else ("local" if principal.owner_id == "local" else "user"),
                principal_id=principal.id or principal.owner_id or "unknown",
                requested_group_id=group,
                trace_id=trace_id,
            )
            logging.getLogger("ragger.security").warning(record.model_dump_json())
            return failure("forbidden_group", trace_id, 403)
    try:
        return Scope(
            group_ids=tuple(groups) if groups is not None else None,
            doc_ids=tuple(UUID(v) for v in body.scope.doc_ids)
            if body.scope.doc_ids is not None
            else None,
        )
    except ValueError:
        return failure("invalid_scope", trace_id, 400)


async def search_events(
    pipeline: SearchPipeline | None,
    body: SearchRequest,
    principal: Principal,
    scope: Scope | None,
    trace_id: str,
    debug: bool,
    rewriter: OpenRouterQueryRewriter | None = None,
) -> AsyncIterator[tuple[str, BaseModel]]:
    start = perf_counter()
    effective_query = body.query
    rewritten_query: str | None = None
    if body.history and rewriter is not None:
        standalone = await rewriter.standalone(body.query, body.history)
        if standalone:
            effective_query = standalone
            rewritten_query = standalone
    try:
        if pipeline is None:
            raise RuntimeError("index_unavailable")
        retrieval = await pipeline.retrieve(effective_query, principal, scope)
        retrieved = perf_counter()
        retrieval_ms = (retrieved - start) * 1000
        yield (
            "stage",
            StageEvent(
                stage="bm25_knn",
                elapsed_ms=retrieval_ms,
                candidates=len({str(p.id) for p in retrieval.bm25 + retrieval.knn}),
            ),
        )
        fused = fuse(retrieval)
        fusion_ms = (perf_counter() - retrieved) * 1000
        yield (
            "stage",
            StageEvent(stage="rrf", elapsed_ms=fusion_ms, candidates=len(fused)),
        )
        drex = getattr(pipeline, "drex", None) if pipeline else None
        drex_result = await filter_with_drex(drex, effective_query, fused)
        drex_ms = drex_result.elapsed_ms
        yield (
            "stage",
            StageEvent(
                stage="drex",
                elapsed_ms=drex_ms,
                candidates=len(drex_result.survivors),
            ),
        )
        rerank = await rerank_candidates(
            getattr(pipeline, "reranker", None),
            effective_query,
            drex_result.survivors,
        )
        yield (
            "stage",
            StageEvent(
                stage="rerank",
                elapsed_ms=rerank.elapsed_ms,
                candidates=len(rerank.ranked),
            ),
        )
        ranked = list(rerank.ranked)
        rrf_rank = {c.chunk_id: i for i, c in enumerate(fused, 1)}
        fragments = []
        for rank, candidate in enumerate(ranked[: body.top_k], 1):
            chunk = chunk_from_index_payload(candidate.point.payload)
            drex_stage = None
            p_yes = drex_result.scores.get(candidate.chunk_id)
            if not drex_result.skipped and p_yes is not None:
                drex_stage = DrexStage(p_yes=p_yes)
            fragments.append(
                Fragment(
                    rank=rank,
                    chunk_id=str(chunk.chunk_id),
                    doc_id=str(chunk.doc_id),
                    title=chunk.title,
                    page=chunk.page,
                    page_end=chunk.page_end,
                    section=chunk.section,
                    text=chunk.text,
                    score=rerank.scores.get(candidate.chunk_id, candidate.score),
                    source=Source(label=f"{chunk.title}, s. {chunk.page}"),
                    stages=Stages(
                        bm25=StagePos(rank=candidate.bm25[0], score=candidate.bm25[1]),
                        knn=StagePos(rank=candidate.knn[0], score=candidate.knn[1]),
                        rrf=StagePos(
                            rank=rrf_rank[candidate.chunk_id],
                            score=candidate.score,
                        ),
                        drex=drex_stage,
                        rerank=StagePos(
                            rank=rank, score=rerank.scores[candidate.chunk_id]
                        )
                        if candidate.chunk_id in rerank.scores
                        else None,
                    ),
                )
            )
        degraded: list[
            Literal["embedding_unavailable", "drex_skipped", "rerank_skipped"]
        ] = []
        if "embedding_unavailable" in retrieval.degraded:
            degraded.append("embedding_unavailable")
        if drex_result.skipped and drex is not None:
            degraded.append("drex_skipped")
        if rerank.skipped:
            degraded.append("rerank_skipped")
        trace_payload = None
        if debug:
            trace_payload = stage_trace(retrieval, fused)
            trace_payload.rerank_skipped = rerank.skipped
            trace_payload.rerank = (
                [
                    TraceCandidate(
                        chunk_id=c.chunk_id, rank=i, score=rerank.scores[c.chunk_id]
                    )
                    for i, c in enumerate(ranked, 1)
                ]
                if not rerank.skipped
                else None
            )
            if drex is not None and drex_result.skipped:
                trace_payload.drex_skipped = True
            elif not drex_result.skipped and drex_result.scores:
                trace_payload.drex = drex_trace(fused, drex_result.scores)
        yield (
            "result",
            SearchResponse(
                trace_id=trace_id,
                query_class="retrieve",
                rewritten_query=rewritten_query,
                abstain=not fragments,
                degraded=degraded,
                results=fragments,
                timings_ms={
                    "bm25_knn": retrieval_ms,
                    "rrf": fusion_ms,
                    "drex": drex_ms,
                    "rerank": rerank.elapsed_ms,
                    "total": (perf_counter() - start) * 1000,
                },
                trace=trace_payload,
                drex_rejected=list(drex_result.rejected)
                if debug and drex_result.rejected
                else None,
            ),
        )
    except Exception:
        # No SDK messages, payloads, query text, or tracebacks leave this boundary.
        logging.getLogger(__name__).warning("index_unavailable")
        yield "error", Error(error="index_unavailable", trace_id=trace_id)


@router.post(
    "/search",
    operation_id="search",
    response_model=SearchResponse,
    responses={
        200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}},
        400: {"model": Error},
        401: {"model": Error},
        429: {"model": Error},
        403: {"model": Error},
        406: {"model": Error},
        503: {"model": Error},
    },
)
async def search(
    body: SearchRequest,
    request: Request,
    principal: PrincipalDep,
    accept: Annotated[str, Header()] = "*/*",
    debug: Annotated[bool, Query()] = False,
) -> Response:
    trace_id = uuid4().hex
    media = response_media(accept)
    if media is None:
        return failure("not_acceptable", trace_id, 406)
    await emit_search_trace_input(request, trace_id=trace_id, query=body.query)
    scope = validate_scope(body, principal, trace_id)
    if isinstance(scope, Response):
        return scope
    pipeline = getattr(request.app.state, "search", None)
    rewriter = getattr(request.app.state, "query_rewriter", None)
    events = search_events(pipeline, body, principal, scope, trace_id, debug, rewriter)
    if media == "text/event-stream":

        async def stream() -> AsyncIterator[str]:
            async for name, payload in events:
                data = payload.model_dump_json(
                    exclude={"trace"} if not debug and name == "result" else set()
                )
                yield f"event: {name}\ndata: {data}\n\n"

        return StreamingResponse(
            stream(),
            media_type=media,
            headers={
                "X-Trace-Id": trace_id,
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )
    async for name, payload in events:
        if name == "result":
            return JSONResponse(
                payload.model_dump(
                    mode="json", exclude={"trace"} if not debug else set()
                ),
                headers={"X-Trace-Id": trace_id},
            )
        if name == "error":
            return failure("index_unavailable", trace_id, 503)
    return failure("index_unavailable", trace_id, 503)
