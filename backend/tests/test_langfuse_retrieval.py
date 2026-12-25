"""QA-01: actual Langfuse export for a deterministic five-stage search."""

import asyncio
import hashlib
import json

import httpx
import pytest
from fastapi import FastAPI
from openrouter_mock import decisions_response
from otlp import events as otlp_events
from pydantic import SecretStr
from test_decisions import candidate

from ragger.decisions import OpenRouterDecisions
from ragger.langfuse_trace import LangfuseTracer
from ragger.qdrant import Principal
from ragger.rerank import OpenRouterRerank
from ragger.search import SearchPipeline
from ragger.search_api import get_principal, router


@pytest.mark.parametrize("provider_down", [False, True])
def test_retrieval_exports_stage_rankings_and_actual_provider_cost(provider_down):
    item = candidate("alice")
    item.point.payload["text"] = "private-fragment"
    item.point.payload["content_hash"] = hashlib.sha256(b"private-fragment").hexdigest()
    events = []

    class Index:
        ready = True

        async def query(self, **kwargs):
            return [item.point] if kwargs["using"] == "sparse" else []

    class BM25:
        def query(self, query):
            return []

    class Embeddings:
        async def embed_query(self, query):
            return []

    def provider(request):
        if provider_down:
            return httpx.Response(503)
        body = json.loads(request.content)
        if "questions" in body:
            data = decisions_response(body)
        else:
            data = {"results": [{"index": 0, "relevance_score": 0.83}]}
        data["usage"] = {"prompt_tokens": 4, "cost": 0.012, "secret": "private-key"}
        return httpx.Response(200, json=data)

    def langfuse(request):
        events.extend(otlp_events(request.content))
        return httpx.Response(200, json={})

    async def run():
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_principal] = lambda: Principal(
            owner_id="alice", group_ids=()
        )
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(provider)) as client,
            httpx.AsyncClient(transport=httpx.MockTransport(langfuse)) as lf,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api,
        ):
            app.state.search = SearchPipeline(
                Index(),
                BM25(),
                Embeddings(),
                OpenRouterDecisions(client, "private-key"),
                OpenRouterRerank(client, "private-key"),
            )
            app.state.langfuse = LangfuseTracer(
                lf,
                base_url="https://lf.test",
                public_key="public",
                secret_key=SecretStr("private-key"),
            )
            response = await api.post(
                "/v1/search",
                json={"query": "pytanie", "pipeline": {"decider": "gemini_decisions"}},
            )
            assert response.status_code == 200
            return response.headers["x-trace-id"]

    trace_id = asyncio.run(run())
    spans = {e["body"]["name"]: e["body"] for e in events if e["type"] == "span-create"}
    for stage, score in (
        ("bm25", 0.5),
        ("rrf", 1 / 61),
        ("gemini_decisions", 1 / 61 if provider_down else 0.9),
        ("rerank", 1 / 61 if provider_down else 0.83),
    ):
        span = spans[stage]
        assert span["traceId"] == trace_id
        assert span["startTime"] <= span["endTime"]
        meta = span["metadata"]
        assert meta["candidate_count"] == 1
        assert meta["top_id"] == item.chunk_id
        assert meta["top_score"] == pytest.approx(score)
    for stage in ("gemini_decisions", "rerank"):
        assert spans[stage]["metadata"]["skipped"] is provider_down
    assert spans["knn"]["metadata"]["candidate_count"] == 0
    generations = [e["body"] for e in events if e["type"] == "generation-create"]
    assert {g["model"] for g in generations} == {
        "google/gemini-decision-1",
        "cohere/rerank-5-pro",
    }
    for generation in generations:
        if provider_down:
            assert "costDetails" not in generation and "usageDetails" not in generation
        else:
            assert generation["costDetails"]["total"] == 0.012
            assert generation["usageDetails"]["input"] == 4
    assert "private-key" not in json.dumps(events)
    # D-138: the trace carries the question, the chunks and the result.
    (root,) = [e["body"] for e in events if e["type"] == "trace-create"]
    assert root["input"]["query"] == "pytanie"
    assert root["output"]["results"][0]["text"] == "private-fragment"
    for stage in ("bm25", "rrf", "gemini_decisions", "rerank"):
        assert spans[stage]["input"] == "pytanie"
        assert spans[stage]["output"][0]["text"] == "private-fragment"
    decided = spans["gemini_decisions"]["output"][0]
    assert (decided["p_yes"] is None) is provider_down
    batch = next(g for g in generations if g["model"] == "google/gemini-decision-1")
    assert "private-fragment" in json.dumps(batch["input"])
    assert ("output" in batch) is not provider_down


def test_query_embedding_has_own_span_with_model_duration_and_cache_flag():
    events = []

    class Index:
        ready = True

        async def query(self, **kwargs):
            return []

    class BM25:
        def query(self, query):
            return []

    class Embeddings:
        def __init__(self):
            self.seen = set()

        def is_cached(self, text):
            return text in self.seen

        async def embed_query(self, text):
            self.seen.add(text)
            return []

    def langfuse(request):
        events.extend(otlp_events(request.content))
        return httpx.Response(200, json={})

    async def run():
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_principal] = lambda: Principal(
            owner_id="alice", group_ids=()
        )
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(langfuse)) as lf,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api,
        ):
            app.state.search = SearchPipeline(Index(), BM25(), Embeddings(), None, None)
            app.state.langfuse = LangfuseTracer(
                lf,
                base_url="https://lf.test",
                public_key="public",
                secret_key=SecretStr("private-key"),
            )
            for _ in range(2):
                response = await api.post("/v1/search", json={"query": "pytanie"})
                assert response.status_code == 200

    asyncio.run(run())
    spans = [e["body"] for e in events if e["type"] == "span-create"]
    embeddings = [s for s in spans if s["name"] == "embedding"]
    assert [s["metadata"]["cache_hit"] for s in embeddings] == [False, True]
    for span in embeddings:
        assert span["metadata"]["model"] == "baai/bge-m3"
        assert span["metadata"]["duration_ms"] >= 0
        assert "pytanie" not in json.dumps(span)
    assert sum(s["name"] == "knn" for s in spans) == 2
