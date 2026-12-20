"""RG-contract-tests: live responses of /v1/search (JSON, SSE, errors, degraded modes)
validated against docs/api/search.openapi.yaml, plus the SSE event snapshot shared with
SimplyBot (docs/api/sse-snapshot.json)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from openapi_check import validate
from test_api_keys import PEPPER
from test_search_api import frames

from ragger.auth.keys import ApiKeyService
from ragger.contracts.search import Fragment, SearchResponse
from ragger.main import create_app
from ragger.search import Retrieval

DOCS = Path(__file__).parents[2] / "docs/api"
SPEC = yaml.safe_load((DOCS / "search.openapi.yaml").read_text())
SNAPSHOT = DOCS / "sse-snapshot.json"
SCHEMAS = SPEC["components"]["schemas"]


def fragment() -> Fragment:
    return Fragment.model_validate(
        {
            "rank": 1,
            "chunk_id": "c1",
            "content_hash": "0" * 64,
            "doc_id": "d1",
            "title": "TOiP",
            "page": 4,
            "page_end": None,
            "section": "Opłaty",
            "text": "Treść",
            "score": 0.9,
            "source": {"label": "TOiP, s. 4"},
            "stages": {k: {"rank": 1, "score": 0.9} for k in ("bm25", "knn", "rrf")},
        }
    )


def check(name: str, payload) -> None:
    assert validate(payload, SCHEMAS[name], SPEC) == []


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    service = ApiKeyService(tmp_path / "a.sqlite", PEPPER)
    gid = service.create_group("g", slug="g")
    service.create_application("App", [gid])
    key = service.create_key(app_name="App", group_ids=[gid], scopes=["read"])
    mode: dict[str, list[str]] = {"degraded": []}

    class Pipeline:
        async def retrieve(self, *args, **kwargs):
            return Retrieval([], [], list(mode["degraded"]))

    with TestClient(create_app()) as client:
        client.app.state.api_keys = service
        client.app.state.search = Pipeline()
        yield client, {"Authorization": f"Bearer {key.key}"}, mode
    service.close()


def test_json_response_matches_the_contract_also_when_degraded(api):
    client, auth, mode = api
    for degraded in (
        [],
        ["embedding_unavailable"],
        ["embedding_unavailable", "rerank_skipped"],
    ):
        mode["degraded"] = degraded
        r = client.post("/v1/search", headers=auth, json={"query": "koszty konta"})
        assert r.status_code == 200
        check("SearchResponse", r.json())
        assert r.json()["abstain"] is True  # no knowledge is a 200, not an error


def test_populated_response_matches_the_contract():
    payload = SearchResponse(
        trace_id="t",
        query_class="retrieve",
        abstain=False,
        degraded=["rerank_skipped"],
        results=[fragment()],
        timings_ms={"total": 1.0},
    ).model_dump(mode="json", exclude={"trace"})  # as the handler does
    check("SearchResponse", payload)


def test_error_responses_match_the_error_schema(api):
    client, auth, _ = api
    for headers, body in (
        (auth, {"query": "q", "top_k": 99}),
        (auth, {"query": "q", "scope": {"group_ids": ["foreign"]}}),
        ({}, {"query": "q"}),
        ({**auth, "Accept": "application/xml"}, {"query": "q"}),
    ):
        r = client.post("/v1/search", headers=headers, json=body)
        assert r.status_code >= 400
        check("Error", r.json())


def _stream(client, auth, mode, degraded):
    mode["degraded"] = degraded
    r = client.post(
        "/v1/search",
        headers={**auth, "Accept": "text/event-stream"},
        json={"query": "koszty konta"},
    )
    assert r.status_code == 200
    return frames(r.text)


def test_sse_frames_match_the_contract_and_the_shared_snapshot(api):
    client, auth, mode = api
    snapshot = {}
    for name, degraded in (("normal", []), ("degraded", ["embedding_unavailable"])):
        events = _stream(client, auth, mode, degraded)
        for event, data in events:
            check("StageEvent" if event == "stage" else "SearchResponse", data)
        snapshot[name] = [
            {"event": event, "keys": sorted(data)} for event, data in events
        ]
        assert events[-1][0] == "result"
        assert [e for e, _ in events].count("result") == 1
    if os.environ.get("RAGGER_UPDATE_SSE_SNAPSHOT") == "1":
        SNAPSHOT.write_text(json.dumps(snapshot, indent=1, sort_keys=True) + "\n")
    frozen = json.loads(SNAPSHOT.read_text())
    for name, expected in frozen.items():
        for got, want in zip(snapshot[name], expected, strict=True):
            assert got["event"] == want["event"]
            # additive fields are fine; a frozen key may not disappear
            assert set(want["keys"]) <= set(got["keys"]), (name, want["event"])
