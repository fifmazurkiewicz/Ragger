"""Helpers for mocking OpenRouter chat completion SSE in tests."""

from __future__ import annotations

import json

import httpx


def openrouter_sse(
    content_chunks: list[str], *, finish_reason: str = "stop"
) -> httpx.Response:
    lines: list[str] = []
    for chunk in content_chunks:
        lines.append(
            "data: "
            + json.dumps({"choices": [{"index": 0, "delta": {"content": chunk}}]})
        )
    lines.append(
        "data: "
        + json.dumps(
            {"choices": [{"index": 0, "delta": {}, "finish_reason": finish_reason}]}
        )
    )
    lines.append("data: [DONE]")
    body = "\n".join(lines) + "\n\n"
    return httpx.Response(
        200,
        content=body.encode(),
        headers={"content-type": "text/event-stream"},
    )


def openrouter_json(content: str, *, finish_reason: str = "stop") -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [
                {
                    "finish_reason": finish_reason,
                    "message": {"content": content},
                }
            ]
        },
    )
