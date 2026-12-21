"""QA-01: Langfuse gets technical metadata over OTLP, never content (D-137)."""

import json

import httpx
import pytest
from fastapi import FastAPI
from otlp import events as otlp_events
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


def test_root_span_is_sent_without_query() -> None:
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
                trace_id="a" * 32,
                name="v1/search",
            )
            await flush_trace(request)

    import asyncio

    asyncio.run(scenario())
    assert len(captured) == 1
    req = captured[0]
    assert req.url.path == "/api/public/otel/v1/traces"
    assert req.headers["x-langfuse-ingestion-version"] == "4"
    (event,) = otlp_events(req.content)
    assert event["type"] == "trace-create"
    assert event["body"]["id"] == "a" * 32
    assert event["body"]["name"] == "v1/search"
    authorization = req.headers.get("authorization", "")
    assert authorization.lower().startswith("basic ")


@pytest.mark.parametrize("accept", ["application/json", "text/event-stream"])
def test_search_emits_langfuse_trace_without_query(accept: str, caplog) -> None:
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
                sent = otlp_events(captured[0].content)
                assert sent[0]["type"] == "trace-create"
                assert sent[0]["body"]["id"] == trace_id
                assert b"co to jest" not in captured[0].content
                spans = {e["body"]["name"]: e["body"] for e in sent[1:]}
                outcome = spans["search_outcome"]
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


def test_concurrent_queries_export_separate_batches():
    import asyncio

    batches = []

    async def collect(request):
        await asyncio.sleep(0)
        batches.append(otlp_events(request.content))
        return httpx.Response(200, json={})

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
        expected = {r.headers["x-trace-id"] for r in responses}
        assert len(batches) == 2
        for root, *stages in batches:
            trace_id = root["body"]["id"]
            expected.remove(trace_id)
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
            return httpx.Response(
                200,
                json={
                    "partialSuccess": {
                        "rejectedSpans": "1",
                        "errorMessage": "synthetic-sensitive-error",
                    }
                },
            )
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
    assert attempts == ["/api/public/otel/v1/traces"]
    assert "langfuse_unavailable" in caplog.text
    assert "synthetic-sensitive-error" not in response.text + caplog.text
