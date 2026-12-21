"""QA-01: Langfuse gets content over OTLP, never credentials (D-138)."""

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

CREDENTIALS = (
    "pytanie rgr_0123456789abcdef.clientSecretValue "
    "sk-or-v1-abcdefgh12345678 Bearer abcdefgh12345678.zz"
)


class EmptyPipeline:
    async def retrieve(self, *_args: object, **_kwargs: object) -> Retrieval:
        return Retrieval([], [], [])


def test_root_span_carries_input_and_redacts_credentials() -> None:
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
            request = Request({"type": "http", "app": app, "headers": []})
            await start_trace(
                request,
                trace_id="a" * 32,
                name="v1/search",
                input={"query": CREDENTIALS},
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
    assert event["body"]["input"] == {
        "query": "pytanie [REDACTED] [REDACTED] [REDACTED]"
    }
    authorization = req.headers.get("authorization", "")
    assert authorization.lower().startswith("basic ")


@pytest.mark.parametrize("accept", ["application/json", "text/event-stream"])
def test_search_trace_has_input_output_and_client_ids(accept: str, caplog) -> None:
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
                        headers={
                            "Accept": accept,
                            "X-Session-Id": "sess-1",
                            "X-User-Id": "user-7",
                            "X-Conversation-Id": "conv-3",
                            "X-Request-Id": "bad id with spaces",
                        },
                    )
                assert_no_leak(response.text, caplog)
                trace_id = response.headers["x-trace-id"]
                assert len(captured) == 1
                sent = otlp_events(captured[0].content)
                assert sent[0]["type"] == "trace-create"
                assert sent[0]["body"]["id"] == trace_id
                assert sent[0]["body"]["input"]["query"] == "co to jest RAG?"
                assert sent[0]["body"]["output"]["trace_id"] == trace_id
                for event in sent:
                    trace = event["body"]["trace"]
                    assert trace["langfuse.session.id"] == "sess-1"
                    assert trace["langfuse.user.id"] == "user-7"
                    assert "langfuse.trace.metadata.conversation_id" in trace
                    # An id that is not identifier-shaped is ignored.
                    assert "langfuse.trace.metadata.request_id" not in trace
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


def test_search_with_api_key_is_tagged_with_the_calling_application(
    authenticated,  # noqa: F811
) -> None:
    client, _, key, _ = authenticated
    events = []

    def collect(request):
        events.extend(otlp_events(request.content))
        return httpx.Response(200, json={})

    client.app.state.langfuse = LangfuseTracer(
        httpx.AsyncClient(transport=httpx.MockTransport(collect)),
        base_url="https://lf.test",
        public_key="public-key",
        secret_key=SecretStr("private-key"),
    )
    response = client.post(
        "/v1/search",
        json={"query": "pytanie"},
        headers={"Authorization": f"Bearer {key.key}"},
    )
    assert response.status_code in (200, 503)
    (app_name,) = {
        e["body"]["trace"]["langfuse.trace.metadata.app_name"] for e in events
    }
    assert events[0]["body"]["trace"]["langfuse.trace.tags"] == [f"app:{app_name}"]
    assert key.key not in json.dumps(events)
