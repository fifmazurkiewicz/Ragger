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


class _CountingReranker(_TopNReranker):
    def __init__(self) -> None:
        self.calls = 0

    async def score(self, query, candidates, top_n=None):  # noqa: ANN001
        self.calls += 1
        return await super().score(query, candidates, top_n)


class _Decisions:
    """Gemini Decisions stand-in: the later the hit, the higher p_yes."""

    def __init__(self, count: int) -> None:
        self.count = count

    def for_model(self, model):  # noqa: ANN001
        return self

    async def score_candidates(self, query, fused):  # noqa: ANN001
        return {c.chunk_id: 0.8 + 0.01 * i for i, c in enumerate(fused)}


def _decided(client, count: int):
    from test_decisions import candidate

    hits = [candidate(f"hit{i}").point for i in range(count)]
    reranker = _CountingReranker()

    class Pipeline:
        decisions = _Decisions(count)

        async def retrieve(self, *args, **kwargs):  # noqa: ANN002, ANN003
            return Retrieval(hits, [], [])

    Pipeline.reranker = reranker
    client.app.state.search = Pipeline()
    client.app.state.query_rewriter = None
    return reranker


@pytest.fixture
def spans(monkeypatch):
    import contextlib

    import ragger.search_api as module

    recorded: dict[str, dict] = {}
    real = module.observation

    @contextlib.contextmanager
    def record(name, *args, **kwargs):  # noqa: ANN002, ANN003
        with real(name, *args, **kwargs) as span:
            yield span
        recorded[name] = dict(span)

    monkeypatch.setattr(module, "observation", record)
    return recorded


def test_simplybot_skips_rerank_when_fewer_candidates_than_top_k(api, spans):
    client, auth, _, _ = api
    reranker = _decided(client, 2)
    r = client.post(
        "/v1/simplybot/search",
        headers=auth,
        json={"query": "koszty konta", "top_k": 10},
    )
    body = r.json()
    assert r.status_code == 200
    assert reranker.calls == 0
    ids = [f["chunk_id"] for f in body["results"]]
    assert len(ids) == 2
    # Gemini Decisions order (highest p_yes first), not RRF order.
    p_yes = [f["stages"]["gemini_decisions"]["p_yes"] for f in body["results"]]
    assert p_yes == sorted(p_yes, reverse=True) and p_yes[0] > p_yes[1]
    assert all(f["stages"]["rerank"] is None for f in body["results"])
    assert "rerank_skipped" not in body["degraded"]  # intentional, not a failure
    meta = spans["rerank"]["metadata"]
    assert meta["skipped"] is True
    assert meta["reason"] == "fewer_candidates_than_top_k"
    assert meta["candidates"] == 2 and meta["top_k"] == 10


def test_simplybot_reranks_when_candidates_reach_top_k(api, spans):
    client, auth, _, _ = api
    reranker = _decided(client, 4)
    r = client.post(
        "/v1/simplybot/search", headers=auth, json={"query": "koszty", "top_k": 4}
    )
    assert r.status_code == 200
    assert reranker.calls == 1
    assert all(f["stages"]["rerank"] is not None for f in r.json()["results"])
    assert "reason" not in spans["rerank"]["metadata"]


def test_search_still_reranks_two_candidates(api, spans):
    client, auth, _, _ = api
    reranker = _decided(client, 2)
    r = client.post("/v1/search", headers=auth, json={"query": "koszty", "top_k": 10})
    assert r.status_code == 200
    assert reranker.calls == 1
    assert "reason" not in spans["rerank"]["metadata"]


def test_leg_timings_are_returned_only_with_debug(api):
    client, auth, _, _ = api
    legs = {"embedding": 11.0, "knn": 22.0, "bm25": 33.0}

    class Pipeline:
        async def retrieve(self, *args, **kwargs):  # noqa: ANN002, ANN003
            return Retrieval([], [], [], dict(legs))

    client.app.state.search = Pipeline()
    client.app.state.query_rewriter = None
    path = "/v1/simplybot/search"
    body = {"query": "koszty"}
    plain = client.post(path, headers=auth, json=body).json()["timings_ms"]
    debug = client.post(f"{path}?debug=true", headers=auth, json=body).json()
    assert not set(legs) & set(plain)  # SimplyBot's response is unchanged
    assert {k: debug["timings_ms"][k] for k in legs} == legs
