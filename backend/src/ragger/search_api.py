"""POST search, one pipeline for JSON and bounded SSE (no replay)."""

import logging
import math
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine, Mapping
from time import perf_counter
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, Query, Request, Response, Security
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.routing import APIRoute
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel
from starlette.background import BackgroundTask

from ragger.agent import JUDGE_FRAGMENTS, MAX_STEPS, judge_sufficiency
from ragger.auth.acl import (
    chunk_visible_to_search_principal,
    foreign_groups,
    log_forbidden_group,
)
from ragger.auth.deps import bearer, require_api_key_if_configured, session_principal
from ragger.config import Settings
from ragger.contracts.chunks import Chunk, chunk_from_index_payload
from ragger.contracts.index import IndexingError
from ragger.contracts.search import (
    DEFAULT_GEMINI_DECISION_MODEL,
    AgentStepTrace,
    Error,
    Fragment,
    GeminiDecisionsStage,
    QueryRewriteTrace,
    SearchPipelineSettings,
    SearchRequest,
    SearchResponse,
    StageEvent,
    StagePos,
    Stages,
    TraceCandidate,
    source_for,
)
from ragger.db.store import LOCAL_OWNER
from ragger.decisions import (
    P_YES_THRESHOLD,
    OpenRouterDecisions,
    decision_trace,
    describe_skip_reason,
    filter_with_decisions,
)
from ragger.doc_metadata import validate_metadata
from ragger.langfuse_trace import (
    flush_trace,
    observation,
    set_trace_output,
    start_trace,
    traced_stream,
)
from ragger.qdrant import Principal, Scope
from ragger.query_rewrite import FIRST_TOKEN_MS, OpenRouterQueryRewriter
from ragger.query_text import normalize_query
from ragger.rerank import RerankResult, rerank_candidates
from ragger.search import (
    SearchPipeline,
    candidate_content,
    candidate_metadata,
    fuse,
    stage_trace,
)


class SearchRoute(APIRoute):
    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()

        async def safe_validation(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError:
                # FastAPI's default errors echo input, which can contain credentials.
                # Owner D-123: invalid pipeline / body → 422.
                return failure("invalid_request", uuid4().hex, 422)

        return safe_validation


router = APIRouter(prefix="/v1", tags=["search"], route_class=SearchRoute)

SEARCH_TRACE_NAME = "v1/search"
SIMPLYBOT_TRACE_NAME = "v1/simplybot/search"
QUERY_NORMALIZE_SKIPPED = "skipped_client_rewritten"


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
    if key.kind == "api_key":
        request.state.spend_key_id = key.id
        request.state.app_name = key.app_name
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


class ChunkContentResponse(BaseModel):
    """Diagnostic chunk body for IDX-07 UI (D-122). Trace itself stays ID-only."""

    chunk_id: UUID
    doc_id: UUID
    title: str
    page: int | None
    page_end: int | None = None
    section: str | None = None
    kind: Literal["text", "table"]
    text: str
    path: str


async def load_chunk_for_principal(
    request: Request, chunk_id: UUID, principal: Principal
) -> Chunk | None:
    """Resolve chunk from memory or Qdrant index; ACL deny ≡ missing (404)."""
    state = getattr(request.app.state, "ragger", None)
    indexer = getattr(state, "indexer", None) if state is not None else None
    index = getattr(request.app.state, "index", None)

    chunk: Chunk | None = None
    memory_store = getattr(indexer, "chunks", None) if indexer is not None else None
    try:
        get_mem = getattr(indexer, "get_chunk", None) if indexer is not None else None
        if isinstance(memory_store, dict) and callable(get_mem):
            # In-memory index is authoritative for tests/local; do not fall through
            # to an unavailable Qdrant and turn a miss into 503.
            chunk = get_mem(chunk_id)
        else:
            get_q = getattr(index, "get_chunk", None) if index is not None else None
            if callable(get_q):
                chunk = await get_q(chunk_id)
    except IndexingError:
        raise
    if chunk is None:
        return None
    if not chunk_visible_to_search_principal(
        kind=principal.kind,
        principal_id=principal.id,
        owner_id=principal.owner_id,
        group_ids=principal.group_ids,
        chunk_owner_id=chunk.owner_id,
        chunk_group_ids=chunk.group_ids,
    ):
        return None
    return chunk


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
    foreign = (
        []
        if principal.kind == "admin"
        else foreign_groups(principal.group_ids, groups or [])
    )
    if foreign:
        log_forbidden_group(
            principal.kind,
            principal.id or principal.owner_id or "unknown",
            foreign[0],
            trace_id,
        )
        return failure("forbidden_group", trace_id, 403)
    try:
        return Scope(
            group_ids=tuple(groups) if groups is not None else None,
            doc_ids=tuple(UUID(v) for v in body.scope.doc_ids)
            if body.scope.doc_ids is not None
            else None,
            metadata=validate_metadata(body.scope.metadata)
            if body.scope.metadata is not None
            else None,
        )
    except ValueError:
        return failure("invalid_scope", trace_id, 400)


# Soft UI budget (flag only). Keep in sync with frontend funnelUtils.SEARCH_BUDGET_MS.
SEARCH_BUDGET_MS = 2000
# `timings_ms` (suma == total): sekwencyjne etapy + `other`; bm25/embedding/knn
# leżą wewnątrz równoległego bloku `bm25_knn` (tylko debug). `rewrite_ttft` to
# podmetryka `rewrite` (D-151): poza sumą.
SEQUENTIAL_TIMING_KEYS = (
    "rewrite",
    "bm25_knn",
    "rrf",
    "gemini_decisions",
    "rerank",
    "agent",
)
DEBUG_TIMING_KEYS = ("bm25", "embedding", "knn")


def _source_url(payload: Mapping[str, object] | None) -> str | None:
    """Manifest link stored in the chunk payload's `metadata` (never user-supplied)."""
    meta = (payload or {}).get("metadata")
    url = meta.get("source_url") if isinstance(meta, dict) else None
    return (
        url
        if isinstance(url, str) and url.startswith(("http://", "https://"))
        else None
    )


def _pipeline_meta(settings: SearchPipelineSettings | None) -> dict[str, object]:
    if settings is None:
        return {"pipeline": None}
    return {
        "pipeline": {
            "stages": settings.stages.model_dump(),
            "decider": settings.decider,
            "gemini_model": settings.gemini_model,
            "decision_threshold": settings.decision_threshold,
        }
    }


def _resolve_decider(
    pipeline: SearchPipeline,
    settings: SearchPipelineSettings | None,
) -> OpenRouterDecisions | None:
    """Decision client for this request; None when unavailable."""
    base = getattr(pipeline, "decisions", None)
    if base is None:
        return None
    model = (
        settings.gemini_model
        if settings and settings.gemini_model
        else DEFAULT_GEMINI_DECISION_MODEL
    )
    client: OpenRouterDecisions = base.for_model(model)
    return client


def _decision_stage_event(
    *,
    candidates: int,
    elapsed_ms: float,
    status: Literal["ok", "disabled", "skipped", "error", "timeout"],
    reason: str | None,
    model: str | None,
    soft_budget_exceeded: bool | None = None,
    retry_after_s: float | None = None,
    threshold: float | None = None,
) -> StageEvent:
    return StageEvent(
        stage="gemini_decisions",
        elapsed_ms=elapsed_ms,
        candidates=candidates,
        status=status,
        reason=reason,
        model=model,
        soft_budget_exceeded=soft_budget_exceeded,
        retry_after_s=retry_after_s,
        threshold=threshold,
    )


async def search_events(
    pipeline: SearchPipeline | None,
    body: SearchRequest,
    principal: Principal,
    scope: Scope | None,
    trace_id: str,
    debug: bool,
    rewriter: OpenRouterQueryRewriter | None = None,
    *,
    llm_upfront: bool = False,
    llm_fallback: bool = False,
    rewrite_budget_s: float = 1.5,
    decision_hard_limit_s: float | None = None,
    endpoint: str = SEARCH_TRACE_NAME,
    client_rewritten: bool = False,
    rerank_top_n: int | None = None,
) -> AsyncIterator[tuple[str, BaseModel]]:
    """`client_rewritten` (D-145): the caller already rewrote the question, so no
    LLM rewrite/normalisation runs here (history, upfront, weak-result fallback)."""
    start = perf_counter()
    # AG-01 (1): deterministic normalisation, always, microseconds.
    normalized_query = normalize_query(body.query)
    effective_query = normalized_query
    rewritten_query: str | None = None
    settings = body.pipeline
    bm25_on = settings.stages.bm25 if settings is not None else True
    knn_on = settings.stages.knn if settings is not None else True
    rerank_on = settings.stages.rerank if settings is not None else True
    llm_reason: Literal["voice", "weak_result", "history"] | None = None
    rewrite_ms: float | None = None
    rewrite_ttft: float | None = None  # sub-metric of `rewrite`, never summed
    log = logging.getLogger(__name__)

    async def llm_rewrite(coro: Awaitable[str | None], query: str) -> str | None:
        nonlocal rewrite_ms, rewrite_ttft
        t0 = perf_counter()
        # Luka w śladzie: przepisanie zapytania (LLM) było niewidoczne w Langfuse.
        with observation("query_rewrite") as span:
            span["input"] = {
                "query": query,
                "history": [turn.model_dump() for turn in body.history],
            }
            FIRST_TOKEN_MS.set(None)
            result = await coro
            rewrite_ttft = FIRST_TOKEN_MS.get()
            span["output"] = result
            span["metadata"] = {
                "reason": llm_reason,
                "rewritten": bool(result),
                "budget_s": rewrite_budget_s,
            }
            if rewrite_ttft is not None:
                span["metadata"]["rewrite_ttft"] = round(rewrite_ttft, 1)
        rewrite_ms = (rewrite_ms or 0.0) + (perf_counter() - t0) * 1000
        if rewrite_ms > rewrite_budget_s * 1000:
            # Soft budget: flag only, the finished rewrite is still used.
            log.warning("query_rewrite_over_budget")
        return result

    if client_rewritten:
        # Visible in Langfuse: the normalisation step was skipped on purpose.
        with observation("query_normalize") as span:
            span["input"] = {"endpoint": endpoint}
            span["output"] = QUERY_NORMALIZE_SKIPPED
            span["metadata"] = {"status": QUERY_NORMALIZE_SKIPPED, "endpoint": endpoint}
    elif rewriter is not None and body.history:
        llm_reason = "history"
        standalone = await llm_rewrite(
            rewriter.standalone(body.query, body.history), body.query
        )
        if standalone:
            effective_query = rewritten_query = standalone
    elif rewriter is not None and llm_upfront:
        # AG-01 (2): spoken/colloquial turns only; typical text queries skip the LLM.
        llm_reason = "voice"
        standalone = await llm_rewrite(
            rewriter.normalize(effective_query), effective_query
        )
        if standalone:
            effective_query = rewritten_query = standalone
    try:
        if pipeline is None:
            raise RuntimeError("index_unavailable")
        judge_client = getattr(pipeline, "decisions", None)
        agent_loop = bool(
            settings is not None
            and settings.agent.search_loop
            and hasattr(rewriter, "refine")
            and rewriter is not None
        )
        # Question for judge/refiner: after AG-01 history/voice resolution.
        agent_question = effective_query
        agent_steps: list[AgentStepTrace] = []
        agent_snaps: list[tuple[Any, ...]] = []
        agent_ms = 0.0
        # Czas wszystkich przebiegów (fallback po słabym wyniku, pętla agenta):
        # lejek ma się sumować do `total`, nie tylko ostatni przebieg.
        passes_ms: dict[str, float] = {}

        def add_pass_ms(key: str, value: float) -> None:
            passes_ms[key] = passes_ms.get(key, 0.0) + value

        for attempt in range(MAX_STEPS if agent_loop else 2):
            pass_start = perf_counter()
            retrieval = await pipeline.retrieve(
                effective_query,
                principal,
                scope,
                bm25_enabled=bm25_on,
                knn_enabled=knn_on,
            )
            retrieved = perf_counter()
            retrieval_ms = (retrieved - pass_start) * 1000
            yield (
                "stage",
                StageEvent(
                    stage="bm25_knn",
                    elapsed_ms=retrieval_ms,
                    candidates=len({str(p.id) for p in retrieval.bm25 + retrieval.knn}),
                    bm25_candidates=len(retrieval.bm25),
                    knn_candidates=len(retrieval.knn),
                ),
            )
            with observation("rrf") as span:
                fused = fuse(retrieval, effective_query)
                span["input"] = effective_query
                span["output"] = candidate_content(
                    (c.chunk_id, c.score, c.point.payload) for c in fused
                )
                span["metadata"] = candidate_metadata(
                    (c.chunk_id, c.score) for c in fused
                )
            fusion_ms = (perf_counter() - retrieved) * 1000
            yield (
                "stage",
                StageEvent(stage="rrf", elapsed_ms=fusion_ms, candidates=len(fused)),
            )
            decision_enabled = settings is None or settings.decider != "none"
            decider_client = (
                _resolve_decider(pipeline, settings) if decision_enabled else None
            )
            decider_choice = (
                settings.decider if settings is not None else "gemini_decisions"
            )
            decision_model = (
                settings.gemini_model
                if settings and settings.gemini_model
                else DEFAULT_GEMINI_DECISION_MODEL
            )
            decision_threshold = (
                settings.decision_threshold if settings is not None else P_YES_THRESHOLD
            )
            if not decision_enabled:
                decision = await filter_with_decisions(None, effective_query, fused)
                decision_ms = 0.0
                # Zawsze wiersz w lejku: brak = wyłączony w ustawieniach.
                yield (
                    "stage",
                    _decision_stage_event(
                        candidates=len(fused),
                        elapsed_ms=0.0,
                        status="disabled",
                        reason="wyłączony w ustawieniach",
                        model=None,
                    ),
                )
            else:
                with observation("gemini_decisions") as span:
                    decision = await filter_with_decisions(
                        decider_client,
                        effective_query,
                        fused,
                        hard_limit_s=decision_hard_limit_s,
                        threshold=decision_threshold,
                    )
                    span["metadata"] = (
                        candidate_metadata(
                            (c.chunk_id, decision.scores.get(c.chunk_id, c.score))
                            for c in decision.survivors
                        )
                        | {
                            "skipped": decision.skipped,
                            "skip_reason": decision.skip_reason,
                            "soft_budget_exceeded": decision.soft_budget_exceeded,
                            "retry_after_s": decision.retry_after_s,
                            "p_yes_values": list(decision.scores.values()),
                            "decider": decider_choice,
                            "threshold": decision_threshold,
                            "model": getattr(decider_client, "model", None),
                            "cost": getattr(decider_client, "last_cost", None),
                        }
                        | _pipeline_meta(settings)
                    )
                    span["input"] = effective_query
                    span["output"] = [
                        row
                        | {
                            "p_yes": decision.scores.get(str(row["id"])),
                            "kept": row["id"]
                            in {c.chunk_id for c in decision.survivors},
                        }
                        for row in candidate_content(
                            (c.chunk_id, c.score, c.point.payload) for c in fused
                        )
                    ]
                decision_ms = decision.elapsed_ms
                if decision.skipped:
                    status: Literal["ok", "disabled", "skipped", "error", "timeout"] = (
                        "timeout" if decision.skip_reason == "timeout" else "error"
                    )
                    reason = describe_skip_reason(
                        decision.skip_reason, decision_hard_limit_s or 15.0
                    )
                else:
                    status = "ok"
                    reason = None
                yield (
                    "stage",
                    _decision_stage_event(
                        candidates=len(decision.survivors),
                        elapsed_ms=decision_ms,
                        status=status,
                        reason=reason,
                        model=decision_model,
                        soft_budget_exceeded=decision.soft_budget_exceeded,
                        retry_after_s=decision.retry_after_s,
                        threshold=decision_threshold,
                    ),
                )
            with observation("rerank") as span:
                survivors = decision.survivors
                # D-147: with fewer candidates than top_k rerank cuts nothing
                # (top_n = top_k, D-146), so SimplyBot skips the Cohere call.
                bypass = (
                    rerank_on
                    and rerank_top_n is not None
                    and 0 < len(survivors) < rerank_top_n
                )
                if bypass:
                    rerank = RerankResult(
                        ranked=tuple(
                            sorted(
                                survivors,
                                key=lambda c: -decision.scores.get(c.chunk_id, 0.0),
                            )
                        ),
                        scores={},
                        skipped=True,
                        elapsed_ms=0.0,
                        bypassed=True,
                    )
                elif not rerank_on:
                    rerank = RerankResult(
                        ranked=tuple(decision.survivors),
                        scores={},
                        skipped=True,
                        elapsed_ms=0.0,
                    )
                else:
                    rerank = await rerank_candidates(
                        getattr(pipeline, "reranker", None),
                        effective_query,
                        decision.survivors,
                        rerank_top_n,
                    )
                span["metadata"] = candidate_metadata(
                    (c.chunk_id, rerank.scores.get(c.chunk_id, c.score))
                    for c in rerank.ranked
                ) | {"skipped": rerank.skipped}
                if rerank.bypassed:
                    span["metadata"] |= {
                        "reason": "fewer_candidates_than_top_k",
                        "candidates": len(survivors),
                        "top_k": rerank_top_n,
                    }
                span["input"] = effective_query
                span["output"] = candidate_content(
                    (
                        c.chunk_id,
                        rerank.scores.get(c.chunk_id, c.score),
                        c.point.payload,
                    )
                    for c in rerank.ranked
                )
            add_pass_ms("bm25_knn", retrieval_ms)
            add_pass_ms("rrf", fusion_ms)
            add_pass_ms("gemini_decisions", decision_ms)
            add_pass_ms("rerank", rerank.elapsed_ms)
            for key, value in retrieval.timings_ms.items():
                add_pass_ms(key, value)
            yield (
                "stage",
                StageEvent(
                    stage="rerank",
                    elapsed_ms=rerank.elapsed_ms,
                    candidates=len(rerank.ranked),
                ),
            )
            ranked = list(rerank.ranked)
            if agent_loop:
                # AG-02: judge sufficiency (decision model noul), then refine and retry.
                t_agent = perf_counter()
                hit_texts = [
                    chunk_from_index_payload(c.point.payload).text
                    for c in ranked[:JUDGE_FRAGMENTS]
                ]
                with observation("agent_step") as span:
                    suff = (
                        0.0
                        if not ranked
                        else await judge_sufficiency(
                            judge_client, agent_question, hit_texts
                        )
                    )
                    sufficient = suff is not None and suff >= P_YES_THRESHOLD
                    refined: str | None = None
                    if suff is not None and not sufficient and attempt + 1 < MAX_STEPS:
                        titles = [
                            chunk_from_index_payload(c.point.payload).title
                            for c in ranked
                        ]
                        refined = await rewriter.refine(  # type: ignore[union-attr]
                            agent_question, effective_query, titles
                        )
                        if not refined or refined in {s.query for s in agent_steps} | {
                            effective_query
                        }:
                            refined = None
                    span["metadata"] = {
                        "step": attempt + 1,
                        "hits": len(ranked),
                        "sufficiency": suff,
                        "sufficient": sufficient,
                        "refined": refined is not None,
                    }
                    span["input"] = {"query": effective_query, "texts": hit_texts}
                    span["output"] = {"sufficiency": suff, "refined_query": refined}
                agent_ms += (perf_counter() - t_agent) * 1000
                agent_steps.append(
                    AgentStepTrace(
                        step=attempt + 1,
                        query=effective_query,
                        hits=len(ranked),
                        sufficiency=suff,
                        sufficient=sufficient,
                        refined_query=refined,
                        elapsed_ms=(perf_counter() - pass_start) * 1000,
                    )
                )
                agent_snaps.append(
                    (
                        retrieval,
                        fused,
                        decision,
                        rerank,
                        ranked,
                        retrieval_ms,
                        fusion_ms,
                        effective_query,
                        rewritten_query,
                    )
                )
                if refined is None:
                    break
                effective_query = rewritten_query = refined
                llm_reason = llm_reason or "weak_result"
                continue
            if (
                ranked
                or attempt
                or not llm_fallback
                or rewriter is None
                or llm_reason is not None
            ):
                break
            # AG-01 (2): no hits left after decisions, so one LLM rewrite.
            llm_reason = "weak_result"
            standalone = await llm_rewrite(
                rewriter.normalize(effective_query), effective_query
            )
            if not standalone or standalone == effective_query:
                break
            effective_query = rewritten_query = standalone
        chosen_step: int | None = None
        if agent_steps:
            # Highest sufficiency wins; ties keep the earlier (less drifted) step.
            best = max(
                range(len(agent_steps)),
                key=lambda i: (
                    -1.0
                    if agent_steps[i].sufficiency is None
                    else agent_steps[i].sufficiency,
                    -i,
                ),
            )
            chosen_step = best + 1
            (
                retrieval,
                fused,
                decision,
                rerank,
                ranked,
                retrieval_ms,
                fusion_ms,
                effective_query,
                rewritten_query,
            ) = agent_snaps[best]
        rrf_rank = {c.chunk_id: i for i, c in enumerate(fused, 1)}
        fragments = []
        for rank, candidate in enumerate(ranked[: body.top_k], 1):
            chunk = chunk_from_index_payload(candidate.point.payload)
            decision_stage = None
            p_yes = decision.scores.get(candidate.chunk_id)
            if not decision.skipped and p_yes is not None:
                decision_stage = GeminiDecisionsStage(p_yes=p_yes)
            fragments.append(
                Fragment(
                    rank=rank,
                    chunk_id=str(chunk.chunk_id),
                    doc_id=str(chunk.doc_id),
                    title=chunk.title,
                    page=chunk.page,
                    page_end=chunk.page_end,
                    section=chunk.section,
                    content_hash=chunk.content_hash,
                    text=chunk.text,
                    source_url=_source_url(candidate.point.payload),
                    score=rerank.scores.get(candidate.chunk_id, candidate.score),
                    source=source_for(chunk.title, chunk.page),
                    stages=Stages(
                        bm25=StagePos(rank=candidate.bm25[0], score=candidate.bm25[1]),
                        knn=StagePos(rank=candidate.knn[0], score=candidate.knn[1]),
                        rrf=StagePos(
                            rank=rrf_rank[candidate.chunk_id],
                            score=candidate.score,
                        ),
                        gemini_decisions=decision_stage,
                        rerank=StagePos(
                            rank=rank, score=rerank.scores[candidate.chunk_id]
                        )
                        if candidate.chunk_id in rerank.scores
                        else None,
                    ),
                )
            )
        degraded: list[
            Literal[
                "embedding_unavailable",
                "gemini_decisions_skipped",
                "rerank_skipped",
            ]
        ] = []
        if "embedding_unavailable" in retrieval.degraded:
            degraded.append("embedding_unavailable")
        if decision.skipped and decider_client is not None:
            degraded.append("gemini_decisions_skipped")
        if rerank.skipped and rerank_on and not rerank.bypassed:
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
            trace_payload.query_rewrite = QueryRewriteTrace(
                original_query=body.query,
                normalized_query=normalized_query,
                rewritten_query=rewritten_query,
                llm_used=rewrite_ms is not None,
                llm_reason=llm_reason if rewrite_ms is not None else None,
                elapsed_ms=rewrite_ms or 0.0,
                over_budget=(rewrite_ms or 0.0) > rewrite_budget_s * 1000,
            )
            if agent_steps:
                trace_payload.agent_loop = agent_steps
                trace_payload.agent_loop_chosen_step = chosen_step
            if decision.skipped and decision.skip_reason:
                trace_payload.decision_skip_reason = decision.skip_reason
            if decider_client is not None and decision.skipped:
                trace_payload.gemini_decisions_skipped = True
            elif not decision.skipped and decision.scores:
                trace_payload.gemini_decisions = decision_trace(fused, decision.scores)
        total_ms = (perf_counter() - start) * 1000
        timings: dict[str, float] = {
            "bm25_knn": passes_ms["bm25_knn"],
            "rrf": passes_ms["rrf"],
            "rerank": passes_ms["rerank"],
            **(
                {k: v for k, v in passes_ms.items() if k in DEBUG_TIMING_KEYS}
                if debug
                else {}
            ),
            **({"rewrite": rewrite_ms} if rewrite_ms is not None else {}),
            **({"rewrite_ttft": rewrite_ttft} if rewrite_ttft is not None else {}),
            **({"agent": agent_ms} if agent_steps else {}),
        }
        if decision_enabled:
            timings["gemini_decisions"] = passes_ms["gemini_decisions"]
        # Reszta `total` poza etapami (serializacja, budowa fragmentów, narzut);
        # bm25_knn to blok równoległy, więc embedding/bm25/knn się nie dodają.
        accounted = sum(timings[k] for k in SEQUENTIAL_TIMING_KEYS if k in timings)
        timings["other"] = max(0.0, total_ms - accounted)
        timings["total"] = total_ms
        # Soft budget (UI flag only); export for QA-15 Langfuse dashboards.
        with observation("search_outcome") as span:
            span["metadata"] = {
                "abstain": not fragments,
                "degraded": list(degraded),
                "budget_ms": SEARCH_BUDGET_MS,
                "budget_exceeded": total_ms > SEARCH_BUDGET_MS,
                "total_ms": total_ms,
                "stages_ms": {k: round(v, 1) for k, v in timings.items()},
                "gemini_decisions_skipped": decision.skipped,
                "rerank_skipped": rerank.skipped,
                "decision_cost": getattr(decider_client, "last_cost", None),
            } | _pipeline_meta(settings)
        response = SearchResponse(
            trace_id=trace_id,
            query_class="retrieve",
            rewritten_query=rewritten_query
            or (effective_query if effective_query != body.query else None),
            abstain=not fragments,
            degraded=degraded,
            results=fragments,
            timings_ms=timings,
            trace=trace_payload,
            gemini_decisions_rejected=list(decision.rejected)
            if debug and decision.rejected
            else None,
        )
        set_trace_output(endpoint, response.model_dump(mode="json"))
        # The question may be logged (D-138); chunk text stays out.
        log.info(
            "search",
            extra={
                "trace_id": trace_id,
                "stages": {key: round(value, 1) for key, value in timings.items()},
                "degraded": list(degraded),
                "results": len(fragments),
                "query": body.query,
                "endpoint": endpoint,
                "query_normalize": QUERY_NORMALIZE_SKIPPED
                if client_rewritten
                else "enabled",
            },
        )
        yield "result", response
    except Exception:
        # No SDK messages, payloads, query text, or tracebacks leave this boundary.
        logging.getLogger(__name__).warning("index_unavailable")
        yield "error", Error(error="index_unavailable", trace_id=trace_id)


@router.get(
    "/chunks/{chunk_id}",
    operation_id="getChunk",
    response_model=ChunkContentResponse,
    responses={
        401: {"model": Error},
        404: {"model": Error},
        503: {"model": Error},
    },
)
async def get_chunk(
    chunk_id: UUID,
    request: Request,
    principal: PrincipalDep,
) -> Response:
    """D-122: lazy chunk text for diagnostic UI; same ACL as /v1/search.

    Does not log chunk text. Out-of-ACL and missing ids both return 404.
    """
    try:
        chunk = await load_chunk_for_principal(request, chunk_id, principal)
    except IndexingError:
        return failure("index_unavailable", uuid4().hex, 503)
    if chunk is None:
        return failure("not_found", uuid4().hex, 404)
    body = ChunkContentResponse(
        chunk_id=chunk.chunk_id,
        doc_id=chunk.doc_id,
        title=chunk.title,
        page=chunk.page,
        page_end=chunk.page_end,
        section=chunk.section,
        kind=chunk.kind,
        text=chunk.text,
        path=chunk.path,
    )
    return JSONResponse(body.model_dump(mode="json"))


_SEARCH_RESPONSES: dict[int | str, dict[str, Any]] = {
    200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}},
    400: {"model": Error},
    401: {"model": Error},
    429: {"model": Error},
    403: {"model": Error},
    406: {"model": Error},
    503: {"model": Error},
}


@router.post(
    "/search",
    operation_id="search",
    response_model=SearchResponse,
    responses=_SEARCH_RESPONSES,
)
async def search(
    body: SearchRequest,
    request: Request,
    principal: PrincipalDep,
    accept: Annotated[str, Header()] = "*/*",
    debug: Annotated[bool, Query()] = False,
) -> Response:
    return await run_search(body, request, principal, accept, debug)


@router.post(
    "/simplybot/search",
    operation_id="simplybotSearch",
    response_model=SearchResponse,
    responses=_SEARCH_RESPONSES,
)
async def simplybot_search(
    body: SearchRequest,
    request: Request,
    principal: PrincipalDep,
    accept: Annotated[str, Header()] = "*/*",
    debug: Annotated[bool, Query()] = False,
) -> Response:
    """D-145: contract of /v1/search; SimplyBot already rewrote the question, so the
    LLM normalisation is skipped. Every other stage is unchanged."""
    return await run_search(
        body,
        request,
        principal,
        accept,
        debug,
        endpoint=SIMPLYBOT_TRACE_NAME,
        client_rewritten=True,
    )


async def run_search(
    body: SearchRequest,
    request: Request,
    principal: Principal,
    accept: str,
    debug: bool,
    *,
    endpoint: str = SEARCH_TRACE_NAME,
    client_rewritten: bool = False,
) -> Response:
    parent_id = getattr(request.state, "pipeline_trace_id", None)
    trace_id = parent_id or uuid4().hex
    media = response_media(accept)
    if media is None:
        return failure("not_acceptable", trace_id, 406)
    background = None
    if parent_id is None:
        await start_trace(
            request,
            trace_id=trace_id,
            name=endpoint,
            input=body.model_dump(mode="json"),
        )
        background = BackgroundTask(flush_trace, request)
    scope = validate_scope(body, principal, trace_id)
    if isinstance(scope, Response):
        scope.background = background
        return scope
    pipeline = getattr(request.app.state, "search", None)
    rewriter = getattr(request.app.state, "query_rewriter", None)
    state = getattr(request.app.state, "ragger", None)
    settings = state.settings if state is not None else Settings()
    events = traced_stream(
        request,
        search_events(
            pipeline,
            body,
            principal,
            scope,
            trace_id,
            debug,
            rewriter,
            # A follow-up already rewritten by /v1/answer is not rewritten twice.
            llm_upfront=settings.query_normalize_enabled
            and not client_rewritten
            and getattr(request.state, "query_voice", False)
            and hasattr(rewriter, "normalize"),
            llm_fallback=settings.query_normalize_enabled
            and not client_rewritten
            and not getattr(request.state, "query_prerewritten", False)
            and hasattr(rewriter, "normalize"),
            rewrite_budget_s=settings.query_rewrite_soft_budget_s,
            decision_hard_limit_s=settings.decision_hard_limit_s,
            endpoint=endpoint,
            client_rewritten=client_rewritten,
            # D-146: SimplyBot gets up to top_k hits, not rerank_top_n.
            rerank_top_n=body.top_k if client_rewritten else None,
        ),
    )
    if media == "text/event-stream":

        async def stream() -> AsyncIterator[str]:
            async for name, payload in events:
                data = payload.model_dump_json(
                    exclude={"trace"} if not debug and name == "result" else set()
                )
                yield f"event: {name}\ndata: {data}\n\n"

        return StreamingResponse(
            stream(),
            background=background,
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
                background=background,
            )
        if name == "error":
            break
    response = failure("index_unavailable", trace_id, 503)
    response.background = background
    return response
