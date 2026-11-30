"""QA-01: Langfuse trace input mirrors /v1/search query (D-120)."""

import json

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from secret_leak import SECRETS, assert_no_leak, capture_all_logs

from ragger.langfuse_trace import LangfuseTracer
from ragger.qdrant import Principal
from ragger.search import Retrieval
from ragger.search_api import get_principal, router


class EmptyPipeline:
    async def retrieve(self, *_args: object) -> Retrieval:
        return Retrieval([], [], [])


def test_record_search_input_sends_trace_create_body() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(207, json={"successes": [], "errors": []})

    async def scenario() -> None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            tracer = LangfuseTracer(
                client,
                base_url="https://langfuse.test",
                public_key=SECRETS["LANGFUSE_PUBLIC_KEY"],
                secret_key=SecretStr(SECRETS["LANGFUSE_SECRET_KEY"]),
            )
            await tracer.record_search_input(
                trace_id="trace-abc", query="pytanie użytkownika"
            )

    import asyncio

    asyncio.run(scenario())
    assert len(captured) == 1
    req = captured[0]
    assert req.url.path == "/api/public/ingestion"
    body = json.loads(req.content)
    event = body["batch"][0]
    assert event["type"] == "trace-create"
    assert event["body"]["id"] == "trace-abc"
    assert event["body"]["name"] == "v1/search"
    assert event["body"]["input"] == "pytanie użytkownika"
    authorization = req.headers.get("authorization", "")
    assert authorization.lower().startswith("basic ")


@pytest.mark.parametrize("accept", ["application/json", "text/event-stream"])
def test_search_emits_langfuse_input_when_configured(accept: str, caplog) -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(207, json={"successes": [], "errors": []})

    async def scenario() -> None:
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_principal] = lambda: Principal(
            owner_id="alice", group_ids=()
        )
        app.state.search = EmptyPipeline()
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler)
        ) as lf_client:
            app.state.langfuse = LangfuseTracer(
                lf_client,
                base_url="https://langfuse.test",
                public_key=SECRETS["LANGFUSE_PUBLIC_KEY"],
                secret_key=SecretStr(SECRETS["LANGFUSE_SECRET_KEY"]),
            )
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api:
                with capture_all_logs(caplog):
                    response = await api.post(
                        "/v1/search",
                        json={"query": "co to jest RAG?", "top_k": 5},
                        headers={"Accept": accept},
                    )
                assert_no_leak(response.text, caplog)
                trace_id = response.headers["x-trace-id"]
                assert len(captured) == 1
                body = json.loads(captured[0].content)
                assert body["batch"][0]["body"]["input"] == "co to jest RAG?"
                assert body["batch"][0]["body"]["id"] == trace_id

    import asyncio

    asyncio.run(scenario())


def test_search_skips_langfuse_without_tracer() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(207, json={"successes": [], "errors": []})

    async def scenario() -> None:
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_principal] = lambda: Principal(
            owner_id="alice", group_ids=()
        )
        app.state.search = EmptyPipeline()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as api:
            response = await api.post(
                "/v1/search",
                json={"query": "brak langfuse", "top_k": 5},
                headers={"Accept": "application/json"},
            )
            assert response.status_code == 200
            assert captured == []

    import asyncio

    asyncio.run(scenario())
