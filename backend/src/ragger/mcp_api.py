"""Stateless MCP Streamable HTTP adapter over Ragger's existing handlers."""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.responses import Response, StreamingResponse

from ragger.answer_api import AnswerRequest, answer
from ragger.auth.deps import require_api_key
from ragger.auth.keys import Principal as AuthPrincipal
from ragger.contracts.search import SearchRequest
from ragger.qdrant import Principal
from ragger.search_api import search

router = APIRouter(tags=["mcp"])
ReadPrincipal = Annotated[AuthPrincipal, Depends(require_api_key("read"))]

TOOLS = [
    {
        "name": "search",
        "description": (
            "Search authorized Ragger documents and return ranked fragments."
        ),
        "inputSchema": SearchRequest.model_json_schema(),
    },
    {
        "name": "answer",
        "description": "Answer from authorized Ragger documents with grounded sources.",
        "inputSchema": AnswerRequest.model_json_schema(),
    },
]


def _rpc_result(request_id: object, result: dict[str, Any]) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": request_id, "result": result})


def _rpc_error(request_id: object, code: int, message: str) -> JSONResponse:
    return JSONResponse(
        {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": message},
        }
    )


def _tool_result(payload: dict[str, Any], *, error: bool = False) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "structuredContent": payload,
        "isError": error,
    }


async def _finish(response: Response) -> None:
    if response.background is not None:
        await response.background()


async def _json_response(response: Response) -> tuple[dict[str, Any], bool]:
    payload = json.loads(bytes(response.body))
    await _finish(response)
    return payload, response.status_code >= 400


async def _answer_response(response: Response) -> tuple[dict[str, Any], bool]:
    if not isinstance(response, StreamingResponse):
        return await _json_response(response)
    events: dict[str, Any] = {}
    buffer = ""
    async for chunk in response.body_iterator:
        buffer += bytes(chunk).decode() if not isinstance(chunk, str) else chunk
    for frame in buffer.split("\n\n"):
        name = ""
        data = ""
        for line in frame.splitlines():
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data += line[5:].strip()
        if name and data:
            events[name] = json.loads(data)
    await _finish(response)
    return events, "answer" not in events


@router.post("/mcp")
async def mcp(
    request: Request, auth_principal: ReadPrincipal, body: dict[str, Any]
) -> Response:
    principal = Principal(
        owner_id=auth_principal.owner_id,
        group_ids=tuple(sorted(auth_principal.group_ids)),
        kind=auth_principal.kind,
        id=auth_principal.id,
    )
    request_id = body.get("id")
    if body.get("jsonrpc") != "2.0" or not isinstance(body.get("method"), str):
        return _rpc_error(request_id, -32600, "Invalid Request")
    method = body["method"]
    if method == "initialize":
        return _rpc_result(
            request_id,
            {
                "protocolVersion": "2025-03-26",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "Ragger", "version": "0.1.0"},
            },
        )
    if method == "notifications/initialized":
        return Response(status_code=202)
    if method == "tools/list":
        return _rpc_result(request_id, {"tools": TOOLS})
    if method != "tools/call":
        return _rpc_error(request_id, -32601, "Method not found")
    params = body.get("params")
    if not isinstance(params, dict) or params.get("name") not in {"search", "answer"}:
        return _rpc_error(request_id, -32602, "Invalid params")
    arguments = params.get("arguments", {})
    if not isinstance(arguments, dict):
        return _rpc_error(request_id, -32602, "Invalid params")
    try:
        if params["name"] == "search":
            payload, failed = await _json_response(
                await search(
                    SearchRequest.model_validate(arguments),
                    request,
                    principal,
                    accept="application/json",
                )
            )
        else:
            payload, failed = await _answer_response(
                await answer(
                    AnswerRequest.model_validate(arguments),
                    request,
                    principal,
                )
            )
    except ValidationError:
        payload, failed = {"error": "invalid_request"}, True
    return _rpc_result(request_id, _tool_result(payload, error=failed))
