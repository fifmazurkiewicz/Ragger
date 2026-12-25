import asyncio
import hashlib
import json

import httpx
import pytest
from test_decisions import candidate

from ragger.rerank import OpenRouterRerank as Rerank
from ragger.rerank import rerank_candidates


def test_rerank_http_order_and_top_five():
    async def run():
        items = [candidate(str(i)) for i in range(8)]

        def handle(request):
            body = json.loads(request.content)
            assert str(request.url) == "https://openrouter.ai/api/v1/rerank"
            assert body["model"] == "cohere/rerank-5-pro"
            assert body["top_n"] == 5
            assert body["documents"] == [c.point.payload["text"] for c in items]
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"index": i, "relevance_score": s}
                        for i, s in zip(
                            [7, 2, 4, 0, 1], [0.99, 0.8, 0.7, 0.6, 0.5], strict=True
                        )
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            result = await rerank_candidates(Rerank(client, "synthetic"), "q", items)
        assert not result.skipped
        assert [c.chunk_id for c in result.ranked] == [
            items[i].chunk_id for i in [7, 2, 4, 0, 1]
        ]
        assert result.scores[items[7].chunk_id] == 0.99

    asyncio.run(run())


@pytest.mark.parametrize(
    "failure",
    [
        "missing_key",
        "http",
        "timeout",
        "duplicate",
        "out_of_range",
        "nan",
        "short",
        "shape",
        "bool",
        "invalid_json",
        "nonfinite",
        "redirect",
    ],
)
def test_rerank_failure_preserves_order(failure):
    async def run():
        items = [candidate(str(i)) for i in range(7)]
        calls = []

        def handle(request):
            calls.append(request)
            if failure == "timeout":
                raise httpx.ReadTimeout("synthetic-private-error")
            if failure == "invalid_json":
                return httpx.Response(200, text="not JSON")
            if failure == "redirect":
                return httpx.Response(302, headers={"location": "https://other.test"})
            if failure == "nonfinite":
                return httpx.Response(
                    200,
                    text=json.dumps(
                        {
                            "results": [
                                {
                                    "index": i,
                                    "relevance_score": float("nan") if i == 0 else 0.8,
                                }
                                for i in range(5)
                            ]
                        }
                    ),
                )
            if failure == "http":
                return httpx.Response(429, text="synthetic-private-error")
            rows = [{"index": i, "relevance_score": 0.8} for i in range(5)]
            if failure == "duplicate":
                rows[1]["index"] = 0
            if failure == "out_of_range":
                rows[0]["index"] = 7
            if failure == "nan":
                rows[0]["relevance_score"] = "NaN"
            if failure == "bool":
                rows[0]["index"] = True
            if failure == "short":
                rows.pop()
            return httpx.Response(
                200, json=[] if failure == "shape" else {"results": rows}
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            result = await rerank_candidates(
                Rerank(client, "" if failure == "missing_key" else "synthetic"),
                "q",
                items,
            )
        assert result.skipped
        assert result.ranked == tuple(items[:5])
        assert result.scores == {}
        assert len(calls) == (0 if failure == "missing_key" else 1)

    asyncio.run(run())


def test_empty_survivors_never_call_provider():
    async def run():
        def handle(request):
            pytest.fail("empty survivors must not incur cost")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            result = await rerank_candidates(Rerank(client, "synthetic"), "q", [])
        assert result.ranked == ()
        assert not result.skipped

    asyncio.run(run())


@pytest.mark.parametrize("sse", [False, True])
@pytest.mark.parametrize("key", ["", "synthetic"])
@pytest.mark.parametrize("top_k", [1, 30])
def test_api_reranks_only_decision_survivors(sse, key, top_k):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from test_search_api import frames

    from ragger.decisions import OpenRouterDecisions
    from ragger.qdrant import Principal
    from ragger.search import Retrieval
    from ragger.search_api import get_principal, router

    items = [candidate(str(i)) for i in range(8)]
    for i, item in enumerate(items):
        item.point.payload["text"] = f"synthetic-document-{i}"
        item.point.payload["content_hash"] = hashlib.sha256(
            item.point.payload["text"].encode()
        ).hexdigest()
    calls = []

    def handle(request):
        body = json.loads(request.content)
        if "questions" in body:
            from openrouter_mock import decisions_response

            return httpx.Response(
                200,
                json=decisions_response(
                    body,
                    {
                        k: (0.1 if k == items[0].chunk_id else 0.9)
                        for k in body["questions"]
                    },
                ),
            )
        calls.append(body)
        assert body["documents"] == [f"synthetic-document-{i}" for i in range(1, 8)]
        return httpx.Response(
            200,
            json={
                "results": [
                    {"index": i, "relevance_score": score}
                    for i, score in zip(
                        [6, 5, 4, 3, 2], [0.9, 0.8, 0.7, 0.6, 0.5], strict=True
                    )
                ]
            },
        )

    with httpx.Client():
        provider = httpx.AsyncClient(transport=httpx.MockTransport(handle))

        class Pipeline:
            decisions = OpenRouterDecisions(provider, "synthetic")
            reranker = Rerank(provider, key)

            async def retrieve(self, *args, **kwargs):
                return Retrieval([c.point for c in items], [], [])

        app = FastAPI()
        app.include_router(router)
        app.state.search = Pipeline()
        app.dependency_overrides[get_principal] = lambda: Principal(
            owner_id="alice", group_ids=()
        )
        with TestClient(app) as api:
            response = api.post(
                "/v1/search?debug=true",
                json={
                    "query": "q",
                    "top_k": top_k,
                    "pipeline": {"decider": "gemini_decisions"},
                },
                headers={"Accept": "text/event-stream"} if sse else {},
            )
        asyncio.run(provider.aclose())
    assert response.status_code == 200
    if sse:
        events = frames(response.text)
        assert [e[1]["stage"] for e in events[:-1]] == [
            "bm25_knn",
            "rrf",
            "gemini_decisions",
            "rerank",
        ]
        data = events[-1][1]
    else:
        data = response.json()
    expected = [7, 6, 5, 4, 3] if key else [1, 2, 3, 4, 5]
    assert [r["chunk_id"] for r in data["results"]] == [
        items[i].chunk_id for i in expected[:top_k]
    ]
    assert data["trace"]["rerank_skipped"] is (not bool(key))
    assert data["degraded"] == ([] if key else ["rerank_skipped"])
    assert len(calls) == bool(key)
    assert "rerank" in data["timings_ms"]
    if key:
        assert data["results"][0]["score"] == 0.9
        assert data["results"][0]["stages"]["rrf"]["score"] != 0.9
        assert data["results"][0]["stages"]["rerank"] == {"rank": 1, "score": 0.9}


@pytest.mark.parametrize("key", ["", "synthetic"])
def test_decision_timeout_keeps_cohere_and_both_fallback_traces(monkeypatch, key):
    from ragger.contracts.search import SearchRequest
    from ragger.decisions import OpenRouterDecisions
    from ragger.qdrant import Principal
    from ragger.search import Retrieval
    from ragger.search_api import search_events

    monkeypatch.setattr("ragger.decisions.DECISION_HARD_LIMIT_MS", 1)
    items = [candidate(str(i)) for i in range(8)]
    calls = []
    cancelled = []

    async def handle(request):
        body = json.loads(request.content)
        if "questions" in body:
            try:
                await asyncio.sleep(1)
            except asyncio.CancelledError:
                cancelled.append(True)
                raise
        calls.append(body)
        assert len(body["documents"]) == 8
        return httpx.Response(
            200,
            json={
                "results": [
                    {"index": i, "relevance_score": score}
                    for i, score in zip(
                        [7, 6, 5, 4, 3], [0.9, 0.8, 0.7, 0.6, 0.5], strict=True
                    )
                ]
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:

            class Pipeline:
                decisions = OpenRouterDecisions(client, "synthetic")
                reranker = Rerank(client, key)

                async def retrieve(self, *args, **kwargs):
                    return Retrieval([c.point for c in items], [], [])

            events = [
                event
                async for event in search_events(
                    Pipeline(),
                    SearchRequest(query="q", pipeline={"decider": "gemini_decisions"}),
                    Principal(owner_id="alice", group_ids=()),
                    None,
                    "trace",
                    True,
                )
            ]
        result = events[-1][1].model_dump()
        assert events[-1][0] == "result"
        assert "drex_skipped" not in result["trace"]
        assert result["trace"]["gemini_decisions_skipped"] is True
        assert result["trace"]["rerank_skipped"] is (not bool(key))
        assert result["degraded"] == (
            ["gemini_decisions_skipped"]
            if key
            else ["gemini_decisions_skipped", "rerank_skipped"]
        )
        expected = [7, 6, 5, 4, 3] if key else [0, 1, 2, 3, 4]
        assert [r["chunk_id"] for r in result["results"]] == [
            items[i].chunk_id for i in expected
        ]

    asyncio.run(run())
    assert cancelled == [True]
    assert len(calls) == bool(key)


def test_rerank_top_n_override_per_call():
    async def run():
        items = [candidate(str(i)) for i in range(12)]

        def handle(request):
            body = json.loads(request.content)
            assert body["top_n"] == 10
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"index": i, "relevance_score": 0.9 - i / 100}
                        for i in range(10)
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            result = await rerank_candidates(Rerank(client, "k"), "q", items, 10)
        assert not result.skipped and len(result.ranked) == 10

    asyncio.run(run())
