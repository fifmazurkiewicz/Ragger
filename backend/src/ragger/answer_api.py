"""API-02: authorized fragments, grounded answer or explicit abstention."""

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from ragger.answer_llm import AnswerPayload
from ragger.contracts.search import Error, Fragment, SearchRequest
from ragger.search_api import PrincipalDep, SearchRoute, search

router = APIRouter(prefix="/v1", tags=["answer"], route_class=SearchRoute)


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
        429: {"model": Error},
        503: {"model": Error},
    },
)
async def answer(
    body: SearchRequest, request: Request, principal: PrincipalDep
) -> Response:
    # API-09: a follow-up is rewritten into a standalone question (fallback: as sent);
    # retrieval and the answer then use that question, not the raw history.
    rewriter = getattr(request.app.state, "question_rewriter", None)
    if body.history:
        question = (
            await rewriter.rewrite(body.query, body.history)
            if rewriter is not None
            else body.query
        )
        body = body.model_copy(update={"query": question, "history": []})
    # Reuse the complete authenticated/scoped search path, including safe failures.
    retrieval = await search(
        body, request, principal, accept="application/json", debug=False
    )
    if not isinstance(retrieval, JSONResponse) or retrieval.status_code != 200:
        return retrieval
    payload = json.loads(bytes(retrieval.body))
    trace_id = payload["trace_id"]

    async def stream() -> AsyncIterator[str]:
        yield f"event: fragments\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
        generator = getattr(request.app.state, "answer_generator", None)
        fragments = [Fragment.model_validate(f) for f in payload["results"]]
        result = AnswerPayload()
        if fragments:
            result = (
                await generator.generate(body.query, fragments)
                if generator is not None
                else AnswerPayload(degraded=["answer_unavailable"])
            )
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
