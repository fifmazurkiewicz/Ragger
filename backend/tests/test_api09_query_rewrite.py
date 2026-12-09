"""API-09 (thin): history → standalone query before retrieval."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from ragger.contracts.search import HistoryTurn
from ragger.main import create_app
from ragger.query_rewrite import OpenRouterQueryRewriter
from ragger.search import Retrieval


def test_rewriter_parses_openrouter_json():
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"standalone_query": "Konto w banku PKO BP"}
                            )
                        }
                    }
                ]
            },
        )

    class StubLoader:
        async def get(self, name: str, *, label: str = "production") -> str:  # noqa: ARG002
            return "Rewrite."

    async def run() -> str | None:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            rewriter = OpenRouterQueryRewriter(
                client,
                "test-key",
                prompt_loader=StubLoader(),  # type: ignore[arg-type]
            )
            return await rewriter.standalone(
                "a tam?",
                [HistoryTurn(role="user", content="Pytam o konto")],
            )

    assert asyncio.run(run()) == "Konto w banku PKO BP"


def test_search_exposes_rewritten_query_when_history_present(
    tmp_path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))

    class FakeRewriter:
        async def standalone(self, query: str, history):  # noqa: ANN001
            assert query == "a tam?"
            assert len(history) == 1
            return "Samodzielne pytanie o opłaty"

    class Empty:
        last_query: str | None = None

        async def retrieve(self, query, principal, scope=None, **kwargs):  # noqa: ANN001
            Empty.last_query = query
            return Retrieval([], [], [])

    app = create_app()
    with TestClient(app) as client:
        from conftest import open_ingest_without_bearer

        open_ingest_without_bearer(client)
        client.app.state.search = Empty()
        client.app.state.query_rewriter = FakeRewriter()
        response = client.post(
            "/v1/search",
            json={
                "query": "a tam?",
                "history": [{"role": "user", "content": "Opłaty za kartę"}],
            },
        )
    assert response.status_code == 200
    body = response.json()
    assert body["rewritten_query"] == "Samodzielne pytanie o opłaty"
    assert Empty.last_query == "Samodzielne pytanie o opłaty"


def test_search_without_history_leaves_rewritten_null(tmp_path, monkeypatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))

    class Empty:
        async def retrieve(self, *args, **kwargs):
            return Retrieval([], [], [])

    app = create_app()
    with TestClient(app) as client:
        from conftest import open_ingest_without_bearer

        open_ingest_without_bearer(client)
        client.app.state.search = Empty()
        response = client.post("/v1/search", json={"query": "samodzielne"})
    assert response.status_code == 200
    assert response.json()["rewritten_query"] is None
