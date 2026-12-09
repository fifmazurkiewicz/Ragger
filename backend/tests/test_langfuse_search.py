"""QA-01: Langfuse trace input mirrors /v1/search query (D-120)."""

import json

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from secret_leak import SECRETS, assert_no_leak, capture_all_logs
from test_search_auth import authenticated  # noqa: F401

from ragger.langfuse_trace import LangfuseTracer
from ragger.qdrant import Principal
from ragger.search import Retrieval
from ragger.search_api import get_principal, router


class EmptyPipeline:
    async def retrieve(self, *_args: object, **_kwargs: object) -> Retrieval:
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
            from starlette.requests import Request

            from ragger.langfuse_trace import flush_trace, start_trace

            app = FastAPI()
            app.state.langfuse = tracer
            request = Request({"type": "http", "app": app})
            await start_trace(
                request,
                trace_id="trace-abc",
                query="pytanie użytkownika",
                name="v1/search",
            )
            await flush_trace(request)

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
                names = {
                    event["body"]["name"]
                    for event in body["batch"]
                    if event["type"] == "span-create"
                }
                assert "search_outcome" in names
                outcome = next(
                    event["body"]
                    for event in body["batch"]
                    if event["type"] == "span-create"
                    and event["body"]["name"] == "search_outcome"
                )
                assert outcome["metadata"]["budget_ms"] == 2000
                assert "budget_exceeded" in outcome["metadata"]
                assert "p_yes_values" not in outcome["metadata"]  # empty retrieval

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


def test_provider_fields_drop_untrusted_usage_and_nonfinite_cost() -> None:
    from ragger.langfuse_trace import provider_fields

    assert provider_fields(
        {
            "model": "provider/model",
            "usage": {
                "prompt_tokens": 2,
                "completion_tokens": False,
                "cost": float("nan"),
                "debug": "private",
            },
        }
    ) == {"model": "provider/model", "usageDetails": {"input": 2}}


def test_concurrent_queries_export_separate_redacted_batches():
    import asyncio

    batches = []

    async def collect(request):
        await asyncio.sleep(0)
        batches.append(json.loads(request.content)["batch"])
        return httpx.Response(207, json={"errors": []})

    async def run():
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_principal] = lambda: Principal(
            owner_id="alice", group_ids=()
        )
        app.state.search = EmptyPipeline()
        secret = "synthetic-credential"
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(collect)) as lf,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api,
        ):
            app.state.langfuse = LangfuseTracer(
                lf,
                base_url="https://lf.test",
                public_key="public-key",
                secret_key=SecretStr(secret),
            )
            responses = await asyncio.gather(
                *(
                    api.post(
                        "/v1/search",
                        json={"query": f"{i} {secret}"},
                        headers={"Accept": "application/json"},
                    )
                    for i in range(2)
                )
            )
        assert [r.status_code for r in responses] == [200, 200]
        expected = {
            r.headers["x-trace-id"]: f"{i} [REDACTED]" for i, r in enumerate(responses)
        }
        assert len(batches) == 2
        for root, *stages in batches:
            trace_id = root["body"]["id"]
            assert root["body"]["input"] == expected.pop(trace_id)
            assert stages and all(s["body"]["traceId"] == trace_id for s in stages)
        assert not expected
        assert secret not in json.dumps(batches)

    asyncio.run(run())


@pytest.mark.parametrize("partial", [False, True])
@pytest.mark.parametrize("endpoint", ["search", "answer"])
def test_failed_export_preserves_api_response(
    endpoint,
    partial,
    authenticated,  # noqa: F811
    caplog,
):
    client, _, key, _ = authenticated
    attempts = []

    def fail(request):
        attempts.append(request.url.path)
        if partial:
            return httpx.Response(207, json={"errors": ["synthetic-sensitive-error"]})
        raise httpx.ReadTimeout("synthetic-sensitive-error")

    client.app.state.langfuse = LangfuseTracer(
        httpx.AsyncClient(transport=httpx.MockTransport(fail)),
        base_url="https://lf.test",
        public_key="public-key",
        secret_key=SecretStr("private-key"),
    )
    response = client.post(
        f"/v1/{endpoint}",
        json={"query": "Dzień dobry"},
        headers={"Authorization": f"Bearer {key.key}", "Accept": "text/event-stream"},
    )
    assert response.status_code == 200
    assert response.headers["x-trace-id"] in response.text
    assert attempts == ["/api/public/ingestion"]
    assert "langfuse_unavailable" in caplog.text
    assert "synthetic-sensitive-error" not in response.text + caplog.text
