"""API-02: authorized fragments, grounded answer or explicit abstention."""

import json
import logging
from collections.abc import AsyncIterator
from typing import Self
from uuid import UUID, uuid4

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import model_validator

from ragger.answer_llm import AnswerPayload
from ragger.contracts.search import Error, Fragment, HistoryTurn, SearchRequest
from ragger.qdrant import Principal
from ragger.search_api import PrincipalDep, SearchRoute, failure, search

router = APIRouter(prefix="/v1", tags=["answer"], route_class=SearchRoute)
LOGGER = logging.getLogger(__name__)
HISTORY_CONTENT_MAX = 4000


def conversation_owner_key(principal: Principal) -> str:
    """Conversations belong to the authenticated caller, never shared across keys."""
    return f"{principal.kind}:{principal.id or principal.owner_id}"


class AnswerRequest(SearchRequest):
    """`/v1/answer` body. With `conversation_id` the server supplies the history."""

    conversation_id: UUID | None = None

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
    body: AnswerRequest, request: Request, principal: PrincipalDep
) -> Response:
    store = request.app.state.ragger.store
    owner_key = conversation_owner_key(principal)
    history = body.history
    if body.conversation_id is not None:
        messages = store.conversation_messages(owner_key, body.conversation_id)
        if messages is None:  # missing or someone else's: indistinguishable
            return failure("conversation_not_found", uuid4().hex, 404)
        history = [
            HistoryTurn(role=role, content=text[:HISTORY_CONTENT_MAX])
            for role, text in messages
        ]
    search_body = SearchRequest(
        query=body.query, scope=body.scope, top_k=body.top_k, history=history
    )
    # Reuse the complete authenticated/scoped search path, including safe failures.
    retrieval = await search(
        search_body, request, principal, accept="application/json", debug=False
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
        stream(),
        media_type="text/event-stream",
        headers={
            "X-Trace-Id": trace_id,
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
