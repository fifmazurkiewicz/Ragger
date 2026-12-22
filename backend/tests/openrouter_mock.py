"""Shared OpenRouter mocks for embeddings and decisions calls."""

import json

import httpx
from test_embeddings import response


def decisions_response(body: dict, scores: dict[str, float] | None = None):
    scores = scores or {}
    answers = {
        key: {"type": "noul", "noul": scores.get(key, 0.9)} for key in body["questions"]
    }
    return {"answers": answers, "id": "dec-mock"}


def openrouter_transport(*, decision_scores: dict[str, float] | None = None):
    decision_scores = decision_scores or {}

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/api/alpha/decisions"):
            body = json.loads(request.content)
            return httpx.Response(
                200,
                json=decisions_response(body, decision_scores),
            )
        body = json.loads(request.content)
        return httpx.Response(200, json=response(body["input"]))

    return httpx.MockTransport(handle)
