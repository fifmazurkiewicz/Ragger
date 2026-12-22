"""D-123: optional per-query pipeline settings on /v1/search."""

from __future__ import annotations

import asyncio
import json
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from openrouter_mock import decisions_response, openrouter_transport
from qdrant_client import AsyncQdrantClient
from test_bm25 import tokenizer
from test_qdrant import chunk

from ragger.bm25 import PolishBM25
from ragger.contracts.search import (
    DEFAULT_GEMINI_DECISION_MODEL,
    GEMINI_DECISION_MODEL_ALLOWLIST,
    SearchPipelineSettings,
    SearchRequest,
)
from ragger.decisions import OpenRouterDecisions
from ragger.embeddings import OpenRouterEmbeddings
from ragger.indexing import TextChunkIndexer
from ragger.qdrant import Principal
from ragger.search import SearchPipeline
from ragger.search_api import get_principal, router


def _app(tmp_path, provider, *, runtime_key="fake"):
    client = AsyncQdrantClient(url="http://unused")
    # Real Qdrant via fixture in integration tests; unit validation needs no index.
    bm25 = PolishBM25(tmp_path / "terms", nlp=tokenizer())
    embeddings = OpenRouterEmbeddings(provider, runtime_key)
    client_d = OpenRouterDecisions(provider, runtime_key)
    index = TextChunkIndexer(client, embeddings, bm25)
    index.collection_name = "test_" + uuid4().hex
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_principal] = lambda: Principal(
        owner_id="alice", group_ids=()
    )
    app.state.search = SearchPipeline(index, bm25, embeddings, client_d)
    return app, index


def test_resolve_decider_uses_gemini_decisions():
    from types import SimpleNamespace

    from ragger.search_api import _resolve_decider

    pipe = SimpleNamespace(decisions=OpenRouterDecisions(httpx.AsyncClient(), "k"))
    client = _resolve_decider(pipe, SearchPipelineSettings())
    assert client is not None
    assert client.model == DEFAULT_GEMINI_DECISION_MODEL


@pytest.mark.parametrize(
    "pipeline",
    [
        {"decider": "drex_max"},
        {"stages": {"bm25": True, "knn": True, "drex": True, "rerank": True}},
    ],
    ids=["decider_drex_max", "stages_drex"],
)
def test_removed_drex_settings_are_rejected(pipeline):
    """3.0.0: Drex Max values are gone from the request contract (D-140)."""
    with pytest.raises(ValueError):
        SearchRequest.model_validate({"query": "opłata", "pipeline": pipeline})


def test_pipeline_settings_require_retrieval_stage():
    with pytest.raises(ValueError, match="bm25 or knn"):
        SearchPipelineSettings.model_validate({"stages": {"bm25": False, "knn": False}})


def test_pipeline_allowlist_rejects_unknown_model():
    with pytest.raises(ValueError, match="allowlist"):
        SearchPipelineSettings.model_validate(
            {
                "decider": "gemini_decisions",
                "gemini_model": "openai/gpt-4o",
            }
        )


def test_pipeline_default_gemini_model():
    cfg = SearchPipelineSettings.model_validate({"decider": "gemini_decisions"})
    assert cfg.gemini_model == DEFAULT_GEMINI_DECISION_MODEL
    assert cfg.gemini_model in GEMINI_DECISION_MODEL_ALLOWLIST


def test_pipeline_rejects_gemini_model_without_gemini_decider():
    with pytest.raises(ValueError, match="gemini_model only"):
        SearchPipelineSettings.model_validate(
            {
                "decider": "none",
                "gemini_model": DEFAULT_GEMINI_DECISION_MODEL,
            }
        )


@pytest.mark.parametrize(
    "pipeline",
    [
        None,
        {"stages": {"bm25": True, "knn": True, "rerank": True}},
        {"stages": {"bm25": True, "knn": False, "rerank": False}},
        {"stages": {"bm25": False, "knn": True, "rerank": True}},
        {"decider": "none"},
        {"decider": "gemini_decisions"},
        {
            "decider": "gemini_decisions",
            "gemini_model": "liquid/d1.2",
        },
    ],
)
def test_search_request_accepts_pipeline_combos(pipeline):
    body = {"query": "opłata", "top_k": 3}
    if pipeline is not None:
        body["pipeline"] = pipeline
    SearchRequest.model_validate(body)


def test_invalid_pipeline_returns_422(tmp_path):
    async def run():
        async with httpx.AsyncClient(transport=openrouter_transport()) as provider:
            app, _ = _app(tmp_path, provider)
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://test"
            ) as api:
                r = await api.post(
                    "/v1/search",
                    json={
                        "query": "x",
                        "pipeline": {
                            "stages": {"bm25": False, "knn": False},
                        },
                    },
                )
                assert r.status_code == 422
                assert r.json()["error"] == "invalid_request"
                bad_model = await api.post(
                    "/v1/search",
                    json={
                        "query": "x",
                        "pipeline": {
                            "decider": "gemini_decisions",
                            "gemini_model": "not/allowed",
                        },
                    },
                )
                assert bad_model.status_code == 422

    asyncio.run(run())


@pytest.mark.integration
def test_gemini_decisions_uses_allowlisted_model(server_url, tmp_path):
    calls: list[dict] = []

    def handle(request: httpx.Request) -> httpx.Response:
        from test_embeddings import response as embed_response

        if request.url.path.endswith("/api/alpha/decisions"):
            body = json.loads(request.content)
            calls.append(body)
            return httpx.Response(
                200,
                json=decisions_response(
                    body, {k: 0.9 for k in body.get("questions", {})}
                ),
            )
        body = json.loads(request.content)
        return httpx.Response(200, json=embed_response(body["input"]))

    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        bm25 = PolishBM25(tmp_path / "terms", nlp=tokenizer())
        own = chunk()
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_principal] = lambda: Principal(
            owner_id="alice", group_ids=()
        )
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as provider:
            embeddings = OpenRouterEmbeddings(provider, "fake")
            client_d = OpenRouterDecisions(provider, "fake")
            index = TextChunkIndexer(client, embeddings, bm25)
            index.collection_name = "test_" + uuid4().hex
            app.state.search = SearchPipeline(index, bm25, embeddings, client_d)
            await index.provision()
            await index.index_chunks([own])
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api:
                r = await api.post(
                    "/v1/search",
                    json={
                        "query": "text",
                        "top_k": 5,
                        "pipeline": {
                            "decider": "gemini_decisions",
                            "gemini_model": "google/gemini-decision-1",
                            "stages": {"rerank": False},
                        },
                    },
                )
                assert r.status_code == 200, r.text
                data = r.json()
                assert "gemini_decisions" in data["timings_ms"]
                assert "drex" not in data["timings_ms"]  # removed in 2.0.0
                assert calls
                assert all(c["model"] == "google/gemini-decision-1" for c in calls)

    asyncio.run(scenario())


@pytest.mark.integration
def test_decider_error_falls_back(server_url, tmp_path):
    def handle(request: httpx.Request) -> httpx.Response:
        from test_embeddings import response as embed_response

        if request.url.path.endswith("/api/alpha/decisions"):
            return httpx.Response(500, json={"error": "boom"})
        body = json.loads(request.content)
        return httpx.Response(200, json=embed_response(body["input"]))

    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        bm25 = PolishBM25(tmp_path / "terms", nlp=tokenizer())
        own = chunk()
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_principal] = lambda: Principal(
            owner_id="alice", group_ids=()
        )
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as provider:
            embeddings = OpenRouterEmbeddings(provider, "fake")
            client_d = OpenRouterDecisions(provider, "fake")
            index = TextChunkIndexer(client, embeddings, bm25)
            index.collection_name = "test_" + uuid4().hex
            app.state.search = SearchPipeline(index, bm25, embeddings, client_d)
            await index.provision()
            await index.index_chunks([own])
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api:
                r = await api.post(
                    "/v1/search",
                    json={
                        "query": "text",
                        "pipeline": {"decider": "gemini_decisions"},
                    },
                )
                assert r.status_code == 200
                data = r.json()
                assert "gemini_decisions_skipped" in data["degraded"]
                assert data["results"]  # survivors = fused

    asyncio.run(scenario())


def test_default_decider_is_gemini_decisions_with_default_model():
    """D-132: a request without pipeline settings runs Gemini Decisions."""
    cfg = SearchPipelineSettings()
    assert cfg.decider == "gemini_decisions"
    assert cfg.gemini_model == DEFAULT_GEMINI_DECISION_MODEL


def test_decision_threshold_defaults_to_075_when_absent():
    """Old clients / saved settings without the field behave as before."""
    assert SearchPipelineSettings().decision_threshold == 0.75
    cfg = SearchPipelineSettings.model_validate({"decider": "gemini_decisions"})
    assert cfg.decision_threshold == 0.75


@pytest.mark.parametrize("value", [0.0, 0.3, 0.75, 1.0])
def test_decision_threshold_accepts_range(value):
    cfg = SearchPipelineSettings.model_validate({"decision_threshold": value})
    assert cfg.decision_threshold == value


@pytest.mark.parametrize("value", [-0.01, 1.01, "high", None, float("nan")])
def test_decision_threshold_rejects_out_of_range(value):
    with pytest.raises(ValueError):
        SearchPipelineSettings.model_validate({"decision_threshold": value})
