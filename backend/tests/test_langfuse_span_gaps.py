"""RG-langfuse-span-gaps: przepisanie zapytania ma własny span (bez treści zapytania).

Langfuse jest atrapą (httpx.MockTransport); żadnych kluczy ani sieci.
"""

import asyncio
import json

import httpx
from fastapi import FastAPI
from otlp import events as otlp_events
from pydantic import SecretStr

from ragger.langfuse_trace import LangfuseTracer
from ragger.qdrant import Principal
from ragger.search import Retrieval
from ragger.search_api import get_principal, router

SECRET_QUERY = "Samodzielne pytanie o opłaty"


class Rewriter:
    def __init__(self, result: str | None) -> None:
        self.result = result

    async def standalone(self, query, history):  # noqa: ANN001
        return self.result


class Empty:
    async def retrieve(self, *_a: object, **_k: object) -> Retrieval:
        return Retrieval([], [], [])


def _run(rewriter: Rewriter) -> tuple[int, list[dict]]:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={})

    async def scenario() -> int:
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_principal] = lambda: Principal(
            owner_id="alice", group_ids=()
        )
        app.state.search = Empty()
        app.state.query_rewriter = rewriter
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as lf:
            app.state.langfuse = LangfuseTracer(
                lf,
                base_url="https://langfuse.test",
                public_key="pk-test",
                secret_key=SecretStr("sk-test"),
            )
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api:
                response = await api.post(
                    "/v1/search",
                    json={
                        "query": "a tam?",
                        "history": [{"role": "user", "content": "Opłaty za kartę"}],
                    },
                )
                return response.status_code

    status = asyncio.run(scenario())
    events = [e for r in captured for e in otlp_events(r.content)]
    return status, events


def _spans(events: list[dict], name: str) -> list[dict]:
    return [
        e["body"]
        for e in events
        if e["type"] == "span-create" and e["body"]["name"] == name
    ]


def test_query_rewrite_has_a_span_with_metadata_only() -> None:
    status, events = _run(Rewriter(SECRET_QUERY))

    assert status == 200
    (span,) = _spans(events, "query_rewrite")
    assert span["metadata"] == {
        "reason": "history",
        "rewritten": True,
        "budget_s": span["metadata"]["budget_s"],
    }
    assert SECRET_QUERY not in json.dumps(span)


def test_unavailable_rewriter_is_visible_as_not_rewritten() -> None:
    status, events = _run(Rewriter(None))

    assert status == 200
    (span,) = _spans(events, "query_rewrite")
    assert span["metadata"]["rewritten"] is False
