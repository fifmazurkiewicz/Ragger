"""API-11 contract, D-115 security and real Qdrant isolation."""

import asyncio
import json
import logging
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from openrouter_mock import openrouter_transport
from qdrant_client import AsyncQdrantClient
from secret_leak import (
    SECRETS,
    assert_no_leak,
    capture_all_logs,
    logs_text,
    set_secret_env,
)
from test_bm25 import tokenizer
from test_qdrant import chunk

from ragger.bm25 import PolishBM25
from ragger.drex import OpenRouterDrexNoul
from ragger.embeddings import OpenRouterEmbeddings
from ragger.indexing import TextChunkIndexer
from ragger.qdrant import Principal
from ragger.search import SearchPipeline
from ragger.search_api import get_principal, router


def frames(text):
    assert text.endswith("\n\n")
    result = []
    for frame in text[:-2].split("\n\n"):
        event, data = frame.split("\n")
        result.append(
            (event.removeprefix("event: "), json.loads(data.removeprefix("data: ")))
        )
    return result


@pytest.mark.integration
@pytest.mark.parametrize("degraded", [False, True])
@pytest.mark.parametrize("decider", ["drex_max", "gemini_decisions"])
def test_search_json_sse_acl_scope_and_debug(server_url, tmp_path, degraded, decider):
    # D-132: both deciders share one contract; only skip/trace/stage keys differ.
    stage = "gemini_decisions" if decider == "gemini_decisions" else "drex"
    # 1.4.0: drex_max reports both the deprecated and the stage-neutral name.
    skipped = (
        ["drex_skipped", "gemini_decisions_skipped"]
        if stage == "drex"
        else ["gemini_decisions_skipped"]
    )

    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        bm25 = PolishBM25(tmp_path / "terms", nlp=tokenizer())
        own, shared = chunk(), chunk("bob", ("team-a",))
        foreign = [chunk("mallory", ("team-b",)) for _ in range(70)]

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_principal] = lambda: Principal(
            owner_id="alice", group_ids=("team-a",)
        )
        async with httpx.AsyncClient(transport=openrouter_transport()) as provider:
            runtime_key = "" if degraded else "fake"
            index_embeddings = OpenRouterEmbeddings(provider, "fake")
            search_embeddings = OpenRouterEmbeddings(provider, runtime_key)
            drex = OpenRouterDrexNoul(provider, runtime_key)
            index = TextChunkIndexer(client, index_embeddings, bm25)
            index.collection_name = "test_" + uuid4().hex
            app.state.search = SearchPipeline(index, bm25, search_embeddings, drex)
            try:
                await index.provision()
                await index.index_chunks(foreign + [own, shared])
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://test"
                ) as api:
                    body = {
                        "query": "text",
                        "top_k": 30,
                        "pipeline": {"decider": decider},
                    }
                    json_response = await api.post("/v1/search", json=body)
                    assert json_response.status_code == 200
                    data = json_response.json()
                    assert data["trace_id"] == json_response.headers["x-trace-id"]
                    assert data["query_class"] == "retrieve" and not data["abstain"]
                    assert data["degraded"] == (
                        ["embedding_unavailable", *skipped, "rerank_skipped"]
                        if degraded
                        else ["rerank_skipped"]
                    )
                    assert {r["chunk_id"] for r in data["results"]} == {
                        str(own.chunk_id),
                        str(shared.chunk_id),
                    }
                    assert "trace" not in data
                    for rank, row in enumerate(data["results"], 1):
                        assert row["rank"] == rank
                        assert len(row["content_hash"]) == 64
                        assert row["stages"]["rrf"]["rank"] >= 1
                        assert row["score"] == row["stages"]["rrf"]["score"]
                        if degraded:
                            assert row["stages"].get("drex") is None
                            assert row["stages"].get("gemini_decisions") is None
                        else:
                            assert row["stages"]["drex"]["p_yes"] == pytest.approx(0.9)
                            # 1.4.0: stage-neutral name, same value as `drex`.
                            assert (
                                row["stages"]["gemini_decisions"]
                                == row["stages"]["drex"]
                            )
                        assert row["stages"]["bm25"]["rank"] >= 1
                        assert (
                            row["stages"]["knn"]["rank"] is None
                            if degraded
                            else row["stages"]["knn"]["rank"] >= 1
                        )
                    debug = (await api.post("/v1/search?debug=true", json=body)).json()
                    assert {p["chunk_id"] for p in debug["trace"]["bm25"]} == {
                        str(own.chunk_id),
                        str(shared.chunk_id),
                    }
                    if degraded:
                        assert debug["trace"][f"{stage}_skipped"] is True
                        assert debug["trace"].get(stage) is None
                    else:
                        assert debug["trace"][stage] is not None
                        assert debug["trace"].get(f"{stage}_skipped") is not True
                        assert all(
                            p["p_yes"] is not None for p in debug["trace"][stage]
                        )
                    # Backward-compatible alias: timings_ms.drex always present.
                    assert "drex" in debug["timings_ms"]
                    stream = await api.post(
                        "/v1/search", json=body, headers={"Accept": "text/event-stream"}
                    )
                    assert stream.status_code == 200 and stream.headers[
                        "content-type"
                    ].startswith("text/event-stream")
                    events = frames(stream.text)
                    assert [e[0] for e in events] == [
                        "stage",
                        "stage",
                        "stage",
                        "stage",
                        "result",
                    ]
                    assert [e[1]["stage"] for e in events[:4]] == [
                        "bm25_knn",
                        "rrf",
                        stage,
                        "rerank",
                    ]
                    assert all("text" not in e[1] for e in events[:4])
                    final = events[-1][1]
                    assert (
                        final["results"] == data["results"]
                        and final["degraded"] == data["degraded"]
                    )
                    assert final["trace_id"] == stream.headers["x-trace-id"]
                    empty = await api.post(
                        "/v1/search",
                        json=body | {"scope": {"doc_ids": [str(foreign[0].doc_id)]}},
                    )
                    assert empty.json()["results"] == [] and empty.json()["abstain"]
                    scoped = await api.post(
                        "/v1/search", json=body | {"scope": {"group_ids": ["team-a"]}}
                    )
                    assert [r["chunk_id"] for r in scoped.json()["results"]] == [
                        str(shared.chunk_id)
                    ]
                    denied = await api.post(
                        "/v1/search",
                        json=body | {"scope": {"group_ids": ["team-b"]}},
                        headers={"Accept": "text/event-stream"},
                    )
                    assert (
                        denied.status_code == 403
                        and denied.json()["error"] == "forbidden_group"
                    )
            finally:
                await client.delete_collection(index.collection_name)
                await client.close()

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "accept,status,media",
    [
        (None, 200, "application/json"),
        ("*/*", 200, "application/json"),
        ("application/json", 200, "application/json"),
        ("text/event-stream", 200, "text/event-stream"),
        ("text/event-stream;q=0, */*;q=1", 200, "application/json"),
        ("application/json;q=0.2, text/event-stream;q=0.9", 200, "text/event-stream"),
        ("application/xml", 406, "application/json"),
        ("*/*;q=0", 406, "application/json"),
    ],
)
def test_accept_negotiation(accept, status, media):
    from fastapi.testclient import TestClient

    from ragger.search import Retrieval

    class EmptyPipeline:
        async def retrieve(self, *args, **kwargs):
            return Retrieval([], [], [])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_principal] = lambda: Principal(
        owner_id="local", group_ids=()
    )
    app.state.search = EmptyPipeline()
    with TestClient(app) as api:
        r = api.post(
            "/v1/search",
            json={"query": "text"},
            headers={} if accept is None else {"Accept": accept},
        )
    assert r.status_code == status and r.headers["content-type"].startswith(media)
    if status == 200:
        result = r.json() if media == "application/json" else frames(r.text)[-1][1]
        assert result["results"] == [] and result["abstain"]


@pytest.mark.parametrize("sse", [False, True])
@pytest.mark.parametrize("phase", ["retrieval", "result"])
def test_search_error_and_forbidden_log_never_leak_secrets(
    monkeypatch, caplog, capfd, sse, phase
):
    from fastapi.testclient import TestClient

    set_secret_env(monkeypatch)
    leaky = " ".join(SECRETS.values())

    class BrokenPipeline:
        async def retrieve(self, *args, **kwargs):
            if phase == "retrieval":
                raise RuntimeError(leaky)
            from test_search import point

            from ragger.search import Retrieval

            hit = point("bad")
            hit.payload = {"private": leaky}
            return Retrieval([hit], [], [])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_principal] = lambda: Principal(
        owner_id="local", group_ids=(), kind="local", id="local"
    )
    app.state.search = BrokenPipeline()
    headers = {"Accept": "text/event-stream"} if sse else {}
    with TestClient(app) as api, capture_all_logs(caplog):
        r = api.post("/v1/search", json={"query": "private-query"}, headers=headers)
        denied = api.post(
            "/v1/search",
            json={"query": "private-query", "scope": {"group_ids": ["denied"]}},
            headers=headers,
        )
    assert denied.status_code == 403
    if sse:
        assert r.status_code == 200
        assert [e[0] for e in frames(r.text)] == (
            ["error"]
            if phase == "retrieval"
            else ["stage", "stage", "stage", "stage", "error"]
        )
    else:
        assert r.status_code == 503 and r.json()["error"] == "index_unavailable"
    records = [record for record in caplog.records if record.name == "ragger.security"]
    assert len(records) == 1
    log = json.loads(records[0].getMessage())
    assert set(log) == {
        "event",
        "principal_kind",
        "principal_id",
        "requested_group_id",
        "trace_id",
    }
    assert log["principal_id"] == log["principal_kind"] == "local"
    assert log["requested_group_id"] == "denied"
    assert "private-query" not in logs_text(caplog)
    out = capfd.readouterr()
    assert_no_leak(
        r.text + denied.text + logs_text(caplog) + out.out + out.err,
        "search JSON/SSE/security log/stdout",
    )


@pytest.mark.parametrize(
    "body",
    [
        {"query": ""},
        {"query": " "},
        {"query": "x" * 2001},
        {"query": "text", "top_k": 0},
        {"query": "text", "top_k": 31},
        {"query": "text", "owner_id": "mallory"},
        {"query": "text", "scope": {"owner_id": "mallory"}},
        {"query": "text", "history": [{"role": "user", "content": "x"}] * 6},
    ],
)
def test_search_rejects_invalid_input(body):
    from fastapi.testclient import TestClient

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_principal] = lambda: Principal(
        owner_id="local", group_ids=()
    )
    with TestClient(app) as api:
        assert api.post("/v1/search", json=body).status_code == 422


def test_validation_error_does_not_echo_secret(monkeypatch, caplog):
    from fastapi.testclient import TestClient

    set_secret_env(monkeypatch)
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_principal] = lambda: Principal(
        owner_id="local", group_ids=()
    )
    with TestClient(app) as api, capture_all_logs(caplog):
        for body in (
            {"query": "text", "owner_id": SECRETS["OPENROUTER_API_KEY"]},
            {"query": "text", "top_k": SECRETS["OPENROUTER_API_KEY"]},
            {"query": "text", "scope": {"group_ids": [""]}},
            {"query": "text", "scope": {"doc_ids": ["not-a-uuid"]}},
        ):
            r = api.post("/v1/search", json=body)
            # RequestValidationError → 422 (D-123); some scope checks still 400.
            assert r.status_code in (400, 422)
            assert_no_leak(r.text, "validation response")
    assert_no_leak(logs_text(caplog), "validation logs")


def test_include_stages_is_rejected_as_invalid_request(caplog):
    """FE historically sent include_stages; OpenAPI/SearchRequest forbid extras."""
    from fastapi.testclient import TestClient
    from pydantic import ValidationError

    from ragger.contracts.search import SearchRequest
    from ragger.search import Retrieval

    body = {
        "query": "ile kosztuje wypłata",
        "top_k": 5,
        "include_stages": True,
    }
    with pytest.raises(ValidationError) as exc:
        SearchRequest.model_validate(body)
    # Prefer logging the detail in tests — production SearchRoute must not echo it.
    logging.getLogger("test.search_contract").info(
        "include_stages validation: %s", exc.value.errors()
    )
    assert any(e.get("loc") == ("include_stages",) for e in exc.value.errors())

    class Empty:
        async def retrieve(self, *args, **kwargs):
            return Retrieval([], [], [])

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_principal] = lambda: Principal(
        owner_id="local", group_ids=()
    )
    with TestClient(app) as api:
        api.app.state.search = Empty()
        rejected = api.post("/v1/search", json=body)
        aligned = api.post(
            "/v1/search",
            json={"query": "ile kosztuje wypłata", "top_k": 5},
        )
    assert rejected.status_code == 422
    assert rejected.json()["error"] == "invalid_request"
    assert "include_stages" not in rejected.text
    assert aligned.status_code == 200
    assert aligned.json()["results"] == []


def test_runtime_matches_search_contract_required_fields_and_bounds():
    from pathlib import Path

    import yaml

    from ragger.main import app

    spec = yaml.safe_load(
        (Path(__file__).parents[2] / "docs/api/search.openapi.yaml").read_text()
    )
    contract = spec["components"]["schemas"]
    runtime = dict(app.openapi()["components"]["schemas"])
    from ragger.contracts.search import StageEvent

    runtime["StageEvent"] = StageEvent.model_json_schema()
    for name in (
        "SearchRequest",
        "SearchResponse",
        "Fragment",
        "Source",
        "Stages",
        "StagePos",
        "StageEvent",
        "Error",
    ):
        expected = (
            contract[name]
            if name != "Source"
            else contract["Fragment"]["properties"]["source"]
        )
        assert set(expected.get("required", [])) <= set(
            runtime[name].get("required", [])
        )
    for field in ("query", "top_k", "history"):
        expected = contract["SearchRequest"]["properties"][field]
        actual = runtime["SearchRequest"]["properties"][field]
        for constraint in ("minLength", "maxLength", "minimum", "maximum", "maxItems"):
            if constraint in expected:
                assert actual[constraint] == expected[constraint]
    operation = app.openapi()["paths"]["/v1/search"]["post"]
    assert set(operation["responses"]["200"]["content"]) == {
        "application/json",
        "text/event-stream",
    }
    assert {"400", "403", "406", "503"} <= set(operation["responses"])
