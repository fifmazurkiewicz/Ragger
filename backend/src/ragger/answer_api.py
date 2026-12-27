"""API-02: authorized fragments, grounded answer or explicit abstention."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from time import perf_counter
from typing import Annotated, Any, Literal, Self
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import model_validator
from starlette.background import BackgroundTask

from ragger.agent import verify_grounding
from ragger.answer_llm import (
    VOICE_PROMPT_NAME,
    AnswerComplete,
    AnswerPayload,
    AnswerToken,
)
from ragger.contracts.search import (
    Error,
    Fragment,
    HistoryTurn,
    SearchRequest,
    SearchResponse,
)
from ragger.langfuse_trace import (
    bind_trace,
    flush_trace,
    observation,
    set_trace_output,
    start_trace,
    traced_stream,
)
from ragger.logs import set_log_context
from ragger.qdrant import Principal
from ragger.router import QueryClass, rule_class
from ragger.search_api import (
    PrincipalDep,
    SearchRoute,
    failure,
    search,
    validate_scope,
)

router = APIRouter(prefix="/v1", tags=["answer"], route_class=SearchRoute)
LOGGER = logging.getLogger(__name__)
HISTORY_CONTENT_MAX = 4000
GATE_MESSAGES = {
    "clarify": (
        "W czym mogę pomóc? Zadaj pytanie dotyczące dokumentów, "
        "na przykład o opłaty, warunki lub procedury."
    ),
    "refuse": (
        "Pomagam w pytaniach o treść dokumentów. "
        "Zadaj pytanie dotyczące dokumentów, a postaram się odpowiedzieć."
    ),
}


def conversation_owner_key(principal: Principal) -> str:
    """Conversations belong to the authenticated caller, never shared across keys."""
    return f"{principal.kind}:{principal.id or principal.owner_id}"


class AnswerRequest(SearchRequest):
    """`/v1/answer` body. With `conversation_id` the server supplies the history."""

    conversation_id: UUID | None = None
    stream_tokens: bool = False
    # F3: `voice` = short spoken answer within `ANSWER_VOICE_BUDGET_S` per turn,
    # no multi-part fan-out. `text` keeps the previous behavior.
    style: Literal["text", "voice"] = "text"

    @model_validator(mode="after")
    def history_or_conversation(self) -> Self:
        if self.conversation_id is not None and self.history:
            raise ValueError("history and conversation_id are mutually exclusive")
        return self


@router.post(
    "/answer",
    operation_id="answer",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "SSE: fragments, answer with sources or abstention, done.",
            "content": {"text/event-stream": {"schema": {"type": "string"}}},
        },
        400: {"model": Error},
        401: {"model": Error},
        403: {"model": Error},
        404: {"model": Error},
        429: {"model": Error},
        503: {"model": Error},
    },
)
async def answer(
    body: AnswerRequest,
    request: Request,
    principal: PrincipalDep,
    debug: Annotated[bool, Query()] = False,
) -> Response:
    trace_id = uuid4().hex
    await start_trace(
        request,
        trace_id=trace_id,
        name="v1/answer",
        input=body.model_dump(mode="json"),
        conversation_id=str(body.conversation_id) if body.conversation_id else None,
    )
    if body.conversation_id is not None:
        set_log_context(conversation_id=str(body.conversation_id))
    LOGGER.info("answer", extra={"trace_id": trace_id, "query": body.query})
    with bind_trace(request):
        response = await _answer(body, request, principal, trace_id, debug=debug)
    response.background = BackgroundTask(flush_trace, request)
    return response


async def _answer(
    body: AnswerRequest,
    request: Request,
    principal: Principal,
    trace_id: str,
    *,
    debug: bool = False,
) -> Response:
    started = perf_counter()
    voice = body.style == "voice"
    budget_s = request.app.state.ragger.settings.answer_voice_budget_s
    deadline = started + budget_s if voice else None
    # A stalled follow-up rewrite may use at most a third of the turn, so the
    # original question still gets an answer.
    rewrite_deadline = started + budget_s / 3 if voice else None
    request.state.query_voice = voice
    store = request.app.state.ragger.store
    owner_key = conversation_owner_key(principal)
    history = body.history
    if body.conversation_id is not None:
        messages = store.conversation_messages(owner_key, body.conversation_id)
        if messages is None:  # missing or someone else's: indistinguishable
            return failure("conversation_not_found", trace_id, 404)
        history = [
            HistoryTurn(role=role, content=text[:HISTORY_CONTENT_MAX])
            for role, text in messages
        ]
    search_body = SearchRequest(
        query=body.query,
        scope=body.scope,
        top_k=body.top_k,
        history=history,
        pipeline=body.pipeline,
    )
    scope = validate_scope(search_body, principal, trace_id)
    if isinstance(scope, JSONResponse):
        return scope
    # Resolve a follow-up once before routing. If rewrite is unavailable, retain
    # the legacy rule-only gate; never classify a context-free short follow-up.
    rewritten = None
    rewriter = getattr(request.app.state, "query_rewriter", None)
    if history and rewriter is not None:
        try:
            rewritten = await _within(
                rewriter.standalone(body.query, history), rewrite_deadline
            )
        except TimeoutError:
            if not voice:
                raise
            rewritten = None  # voice budget: keep the legacy rule-only gate
        search_body = search_body.model_copy(update={"history": []})
    if rewritten:
        search_body = SearchRequest(
            query=rewritten,
            scope=body.scope,
            top_k=body.top_k,
            pipeline=body.pipeline,
        )
        request.state.query_prerewritten = True
    label = await _classify(
        request, rewritten or body.query, has_history=bool(history) and not rewritten
    )
    gated = label if label in GATE_MESSAGES else None
    if gated is not None:
        # A stopped question must not bypass the scope check (403 forbidden_group).
        scope = validate_scope(search_body, principal, trace_id)
        if isinstance(scope, JSONResponse):
            return scope
        set_trace_output("v1/answer", GATE_MESSAGES[gated])
        return _gated_response(
            gated, body, store=store, owner_key=owner_key, trace_id=trace_id
        )
    if label == "decompose" and not voice:  # fan-out does not fit a voice turn
        scope = validate_scope(search_body, principal, trace_id)
        if isinstance(scope, JSONResponse):
            return scope
        decomposer = getattr(request.app.state, "question_decomposer", None)
        parts = (
            await decomposer.decompose(rewritten or body.query)
            if decomposer
            else [body.query]
        )
        if len(parts) > 1:
            from ragger.answer_decomposition import decomposed_response

            return await decomposed_response(
                body, search_body, request, principal, parts, trace_id
            )
    # Reuse the complete authenticated/scoped search path, including safe failures.
    request_started = perf_counter()
    retrieval = await search(
        search_body, request, principal, accept="application/json", debug=debug
    )
    if not isinstance(retrieval, JSONResponse) or retrieval.status_code != 200:
        return retrieval
    payload = json.loads(bytes(retrieval.body))
    if rewritten:
        payload["rewritten_query"] = rewritten
    search_timings = payload.get("timings_ms") or {}

    async def stream() -> AsyncIterator[str]:
        yield f"event: fragments\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        generator = getattr(request.app.state, "answer_generator", None)
        fragments = [Fragment.model_validate(f) for f in payload["results"]]
        result = AnswerPayload()
        weak = _below_abstain_threshold(
            fragments, request.app.state.ragger.settings.answer_min_rerank_score
        )
        client_ttft_ms: float | None = None
        client_ttlt_ms: float | None = None
        if fragments and not weak and generator is not None and voice:
            try:
                async for event in _events_within(
                    generator.generate_stream(
                        body.query, fragments, prompt_name=VOICE_PROMPT_NAME
                    ),
                    deadline,
                ):
                    if isinstance(event, AnswerToken) and event.text:
                        if body.stream_tokens:
                            if client_ttft_ms is None:
                                client_ttft_ms = (
                                    perf_counter() - request_started
                                ) * 1000
                            token_data = json.dumps(
                                {"text": event.text}, ensure_ascii=False
                            )
                            yield f"event: token\ndata: {token_data}\n\n"
                    elif isinstance(event, AnswerComplete):
                        result = event.payload
                        client_ttlt_ms = (perf_counter() - request_started) * 1000
                        break  # never discard a finished answer at the deadline
            except TimeoutError:
                result = AnswerPayload(degraded=["answer_timeout"])
        elif fragments and not weak and generator is not None:
            if body.stream_tokens:
                async for event in generator.generate_stream(body.query, fragments):
                    if isinstance(event, AnswerToken) and event.text:
                        if client_ttft_ms is None:
                            client_ttft_ms = (perf_counter() - request_started) * 1000
                        token_data = json.dumps(
                            {"text": event.text}, ensure_ascii=False
                        )
                        yield f"event: token\ndata: {token_data}\n\n"
                    elif isinstance(event, AnswerComplete):
                        result = event.payload
                        client_ttlt_ms = (perf_counter() - request_started) * 1000
            else:
                result = await generator.generate(body.query, fragments)
        elif fragments and not weak:
            result = AnswerPayload(degraded=["answer_unavailable"])
        result = enforce_cited_evidence(
            result, fragments, request.app.state.ragger.settings.answer_min_rerank_score
        )
        if (
            body.pipeline is not None
            and body.pipeline.agent.verify_grounding
            and not voice
        ):
            # AG-03: per-sentence grounding check (decision model noul), opt-in.
            with observation("grounding") as span:
                result = await verify_grounding(
                    getattr(
                        getattr(request.app.state, "search", None), "decisions", None
                    ),
                    body.query,
                    result,
                    fragments,
                )
                span["output"] = result.model_dump(mode="json")
                span["metadata"] = {
                    "checked": result.grounding.checked if result.grounding else 0,
                    "removed": len(result.grounding.removed) if result.grounding else 0,
                    "skipped": "grounding_skipped" in result.degraded,
                }
        if body.stream_tokens and (
            client_ttft_ms is not None or client_ttlt_ms is not None
        ):
            timings = dict(result.timings_ms)
            if client_ttft_ms is not None:
                timings["ttft_ms"] = client_ttft_ms
            if client_ttlt_ms is not None:
                timings["ttlt_ms"] = client_ttlt_ms
            result = result.model_copy(update={"timings_ms": timings})
        result = _with_answer_timings(result, search_timings, request_started)
        output = result.model_dump(mode="json") | {"rewritten_query": rewritten}
        set_trace_output("v1/answer", output)
        with observation("answer_outcome") as span:
            span["output"] = output
            span["metadata"] = {
                "abstain": result.abstain,
                "degraded": list(result.degraded),
                "total_ms": result.timings_ms.get("total_ms"),
                "stages_ms": {k: round(v, 1) for k, v in result.timings_ms.items()},
            }
        if body.conversation_id is not None:
            try:
                store.add_turn(
                    owner_key,
                    body.conversation_id,
                    question=body.query,
                    answer=result.text,
                    abstain=result.abstain,
                    trace_id=trace_id,
                )
            except Exception:
                # Never log the conversation content; the answer is still delivered.
                LOGGER.warning("conversation turn not persisted")
        yield f"event: answer\ndata: {result.model_dump_json()}\n\n"
        yield f"event: done\ndata: {json.dumps({'trace_id': trace_id})}\n\n"

    return StreamingResponse(
        traced_stream(request, stream()),
        media_type="text/event-stream",
        headers={
            "X-Trace-Id": trace_id,
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


def _remaining(deadline: float | None) -> float | None:
    if deadline is None:
        return None
    left = deadline - perf_counter()
    if left <= 0:
        raise TimeoutError
    return left


async def _within(awaitable: Any, deadline: float | None) -> Any:
    """Await under the voice deadline; `None` deadline = unbounded (text style)."""
    try:
        left = _remaining(deadline)
    except TimeoutError:
        awaitable.close()  # never-started coroutine: avoid "never awaited"
        raise
    return await asyncio.wait_for(awaitable, left)


async def _events_within[T](
    events: AsyncIterator[T], deadline: float | None
) -> AsyncIterator[T]:
    """Pull each event under the remaining budget; never yield inside a timeout
    scope, so cancellation hits the provider call, not the SSE consumer."""
    iterator = aiter(events)
    try:
        while True:
            try:
                left = _remaining(deadline)
                event = await asyncio.wait_for(anext(iterator), left)
            except StopAsyncIteration:
                return
            yield event
    finally:
        aclose = getattr(iterator, "aclose", None)
        if aclose is not None:
            await aclose()


async def _classify(request: Request, query: str, *, has_history: bool) -> QueryClass:
    """Follow-ups retain the rule-only gate; standalone parts get their own class."""
    router = getattr(request.app.state, "query_router", None)
    with observation("router") as span:
        probabilities: dict[str, float] | None = None
        if has_history or router is None:
            rule = rule_class(query)
            label: QueryClass = rule or "retrieve"
            source = "rule" if rule else "fallback"
        else:
            decision = await router.classify(query)
            label = decision.label
            source = decision.source
            probabilities = decision.probabilities
        span["input"] = query
        span["output"] = label
        metadata: dict[str, object] = {
            "query_class": label,
            "source": source,
            "candidate_count": 1,
            "top_id": label,
            "top_score": None,
        }
        if probabilities:
            top_id, top_score = max(probabilities.items(), key=lambda item: item[1])
            metadata.update(
                candidate_count=len(probabilities), top_id=top_id, top_score=top_score
            )
        span["metadata"] = metadata
        return label


def _gated_response(
    label: str,
    body: AnswerRequest,
    *,
    store: Any,
    owner_key: str,
    trace_id: str,
) -> Response:
    message = GATE_MESSAGES[label]
    fragments = SearchResponse(
        trace_id=trace_id,
        query_class=label,  # type: ignore[arg-type]
        message=message,
        abstain=True,
        degraded=[],
        results=[],
        timings_ms={},
    )
    result = AnswerPayload(text=message)
    if body.conversation_id is not None:
        try:
            store.add_turn(
                owner_key,
                body.conversation_id,
                question=body.query,
                answer=message,
                abstain=True,
                trace_id=trace_id,
            )
        except Exception:
            LOGGER.warning("conversation turn not persisted")

    async def stream() -> AsyncIterator[str]:
        gate = fragments.model_dump_json(exclude_none=True)
        yield f"event: fragments\ndata: {gate}\n\n"
        yield f"event: answer\ndata: {result.model_dump_json()}\n\n"
        yield f"event: done\ndata: {json.dumps({'trace_id': trace_id})}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "X-Trace-Id": trace_id,
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


def _with_answer_timings(
    result: AnswerPayload,
    search_timings: dict[str, float],
    request_started: float,
) -> AnswerPayload:
    """Merge generation timings with search `gemini_decisions` and `total_ms`."""
    timings = dict(result.timings_ms)
    decision = search_timings.get("gemini_decisions")
    if isinstance(decision, (int, float)):
        timings["gemini_decisions"] = float(decision)
    timings["total_ms"] = (perf_counter() - request_started) * 1000
    return result.model_copy(update={"timings_ms": timings})


def _below_abstain_threshold(fragments: list[Fragment], minimum: float | None) -> bool:
    """API-08: weak evidence -> "Nie wiem." without paying for the answer LLM.

    Only Cohere scores are comparable with the threshold; when rerank was skipped
    (RRF scores) or any fragment lacks a rerank stage, the check does not apply."""
    if minimum is None:
        return False
    scores = _rerank_scores(fragments)
    return scores is not None and bool(scores) and max(scores) < minimum


def _rerank_scores(fragments: list[Fragment]) -> list[float] | None:
    """Cohere scores aligned with `fragments`, or None when any fragment lacks a
    rerank score (rerank skipped: RRF scores are not comparable)."""
    scores = [
        f.stages.rerank.score
        for f in fragments
        if f.stages.rerank is not None and f.stages.rerank.score is not None
    ]
    return scores if len(scores) == len(fragments) else None


def enforce_cited_evidence(
    result: AnswerPayload, fragments: list[Fragment], minimum: float | None
) -> AnswerPayload:
    """F4: an answer must rest on at least one fragment at or above the API-08
    threshold. When every cited fragment is weak, return the safe "Nie wiem."
    (the pre-LLM gate only checks the best fragment, not what the model cited)."""
    if minimum is None or result.abstain or not result.sources:
        return result
    scores = _rerank_scores(fragments)
    if scores is None:
        return result
    # Match by chunk_id, not position: the generator may cite a subset/prefix.
    by_chunk = {f.chunk_id: score for f, score in zip(fragments, scores, strict=True)}
    if any(by_chunk.get(s.chunk_id, minimum) >= minimum for s in result.sources):
        return result
    return AnswerPayload(timings_ms=result.timings_ms)
