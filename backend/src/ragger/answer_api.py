"""API-02: SSE retrieval placeholder; generation remains unimplemented."""

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from ragger.contracts.search import Error, SearchRequest
from ragger.search_api import PrincipalDep, SearchRoute, search

router = APIRouter(prefix="/v1", tags=["answer"], route_class=SearchRoute)


@router.post(
    "/answer",
    operation_id="answer",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Stub SSE: fragments, answer (abstain/stub=true), done.",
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
    # Reuse the complete authenticated/scoped search path, including safe failures.
    retrieval = await search(
        body, request, principal, accept="application/json", debug=False
    )
    if not isinstance(retrieval, JSONResponse) or retrieval.status_code != 200:
        return retrieval
    payload = json.loads(bytes(retrieval.body))
    trace_id = payload["trace_id"]

    async def stream() -> AsyncIterator[str]:
        for name, data in (
            ("fragments", payload),
            ("answer", {"text": "Nie wiem.", "abstain": True, "stub": True}),
            ("done", {"trace_id": trace_id}),
        ):
            yield f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "X-Trace-Id": trace_id,
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
