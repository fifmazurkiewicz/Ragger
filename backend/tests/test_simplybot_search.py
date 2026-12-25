"""D-145: /v1/simplybot/search = contract of /v1/search, no LLM normalisation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from test_api_keys import PEPPER

from ragger.auth.keys import ApiKeyService
from ragger.main import create_app
from ragger.search import Retrieval

PATHS = ("/v1/search", "/v1/simplybot/search")


class _Rewriter:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def normalize(self, query):  # noqa: ANN001
        self.calls.append("normalize")
        return "przepisane"

    async def standalone(self, query, history):  # noqa: ANN001
        self.calls.append("standalone")
        return "samodzielne"


class _Pipeline:
    def __init__(self) -> None:
        self.seen: list[str] = []

    async def retrieve(self, query, principal, scope=None, **kwargs):  # noqa: ANN001
        self.seen.append(query)
        return Retrieval([], [], [])


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    service = ApiKeyService(tmp_path / "a.sqlite", PEPPER)
    gid = service.create_group("g", slug="g")
    service.create_application("App", [gid])
    key = service.create_key(app_name="App", group_ids=[gid], scopes=["read"])
    rewriter, pipeline = _Rewriter(), _Pipeline()
    with TestClient(create_app()) as client:
        client.app.state.api_keys = service
        client.app.state.search = pipeline
        client.app.state.query_rewriter = rewriter
        yield client, {"Authorization": f"Bearer {key.key}"}, rewriter, pipeline
    service.close()


def _comparable(body: dict) -> dict:
    body = {k: v for k, v in body.items() if k not in ("trace_id", "timings_ms")}
    return body


def test_response_equals_search_with_normalisation_disabled(tmp_path, monkeypatch):
    monkeypatch.setenv("QUERY_NORMALIZE_ENABLED", "false")
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    service = ApiKeyService(tmp_path / "a.sqlite", PEPPER)
    gid = service.create_group("g", slug="g")
    service.create_application("App", [gid])
    key = service.create_key(app_name="App", group_ids=[gid], scopes=["read"])
    auth = {"Authorization": f"Bearer {key.key}"}
    with TestClient(create_app()) as client:
        client.app.state.api_keys = service
        client.app.state.search = _Pipeline()
        client.app.state.query_rewriter = None
        a, b = (
            client.post(p, headers=auth, json={"query": "koszty konta"}) for p in PATHS
        )
    service.close()
    assert a.status_code == b.status_code == 200
    assert _comparable(a.json()) == _comparable(b.json())
    assert set(a.json()["timings_ms"]) == set(b.json()["timings_ms"])


def test_never_calls_the_llm_rewriter_even_for_weak_result_and_history(api):
    client, auth, rewriter, pipeline = api
    body = {
        "query": "wypłata poza EOG",
        "history": [{"role": "user", "content": "Opłaty"}],
    }
    r = client.post("/v1/simplybot/search?debug=true", headers=auth, json=body)
    assert r.status_code == 200
    assert rewriter.calls == []
    assert pipeline.seen == ["wypłata poza EOG"]  # single pass, question untouched
    rw = r.json()["trace"]["query_rewrite"]
    assert rw["llm_used"] is False and rw["rewritten_query"] is None
    # the unchanged endpoint still rewrites (history turn)
    client.post("/v1/search", headers=auth, json=body)
    assert rewriter.calls == ["standalone"]


def test_acl_and_auth_match_search(api):
    client, auth, _, _ = api
    cases = (
        (auth, {"query": "q", "scope": {"group_ids": ["foreign"]}}),
        (auth, {"query": "q", "top_k": 99}),
        ({}, {"query": "q"}),
        ({**auth, "Accept": "application/xml"}, {"query": "q"}),
    )
    for headers, body in cases:
        a, b = (client.post(p, headers=headers, json=body) for p in PATHS)
        assert a.status_code == b.status_code >= 400
        assert _comparable(a.json()) == _comparable(b.json())


def test_sse_stream_same_events(api):
    client, auth, _, _ = api
    client.app.state.query_rewriter = None  # /v1/search would run a second pass
    headers = {**auth, "Accept": "text/event-stream"}
    a, b = (
        client.post(p, headers=headers, json={"query": "koszty"}).text.count("event:")
        for p in PATHS
    )
    assert a == b > 0


class _TopNReranker:
    """Cohere stand-in that, like the real one, keeps the requested top_n."""

    _api_key = "synthetic-key"
    top_n = 5  # Settings.rerank_top_n default

    async def score(self, query, candidates, top_n=None):  # noqa: ANN001
        keep = min(top_n or self.top_n, len(candidates))
        return [(i, 0.9 - i * 0.01) for i in range(keep)]


def _ranked_pipeline(count: int):
    from test_decisions import candidate

    hits = [candidate(f"hit{i}").point for i in range(count)]

    class Pipeline:
        reranker = _TopNReranker()

        async def retrieve(self, *args, **kwargs):  # noqa: ANN002, ANN003
            return Retrieval(hits, [], [])

    return Pipeline()


def _results(client, auth, path, top_k):
    client.app.state.search = _ranked_pipeline(12)
    client.app.state.query_rewriter = None
    body = {"query": "koszty konta"} | ({} if top_k is None else {"top_k": top_k})
    r = client.post(path, headers=auth, json=body)
    assert r.status_code == 200
    return r.json()["results"]


def test_simplybot_top_k_10_returns_up_to_10(api):
    client, auth, _, _ = api
    results = _results(client, auth, "/v1/simplybot/search", 10)
    assert 5 < len(results) <= 10  # was capped at rerank_top_n=5


def test_simplybot_top_k_3_returns_up_to_3(api):
    client, auth, _, _ = api
    assert len(_results(client, auth, "/v1/simplybot/search", 3)) <= 3


def test_search_keeps_published_cap_of_5_for_top_k_10(api):
    client, auth, _, _ = api
    assert len(_results(client, auth, "/v1/search", 10)) == 5
    assert len(_results(client, auth, "/v1/search", None)) == 5
