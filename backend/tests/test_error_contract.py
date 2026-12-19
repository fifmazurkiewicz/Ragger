"""RG-ERROR-CONTRACT: closed error catalog, Retry-After and degraded markers on the
SimplyBot-facing surface. Expected behavior from docs/api/search.openapi.yaml and
docs/api/errors.md: the bot must tell "no knowledge" from "overload" by code alone."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from test_api_keys import PEPPER

from ragger.api.errors import ERROR_CATALOG, RETRY_AFTER_STATUSES
from ragger.auth.keys import ApiKeyService
from ragger.contracts.search import SearchResponse
from ragger.main import create_app
from ragger.search import Retrieval

ROOT = Path(__file__).parents[2]
SRC = ROOT / "backend/src/ragger"


@pytest.fixture
def surface(tmp_path, monkeypatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    service = ApiKeyService(tmp_path / "a.sqlite", PEPPER)
    gid = service.create_group("g", slug="g")
    service.create_application("App", [gid])
    key = service.create_key(app_name="App", group_ids=[gid], scopes=["read"])
    tight = service.create_key(
        app_name="App", group_ids=[gid], scopes=["read"], rate_limit_per_minute=2
    )
    writer_only = service.create_key(app_name="App", group_ids=[gid], scopes=["write"])

    class Empty:
        async def retrieve(self, *args, **kwargs):
            return Retrieval([], [], [])

    with TestClient(create_app()) as client:
        client.app.state.api_keys = service
        client.app.state.search = Empty()
        yield client, key.key, writer_only.key, tight.key
    service.close()


def _cases(ok: str, write_only: str):
    bearer = {"Authorization": f"Bearer {ok}"}
    return {
        "bad_json": ("post", "/v1/search", bearer, b"{nope"),
        "missing_query": ("post", "/v1/search", bearer, {}),
        "top_k_over_limit": ("post", "/v1/search", bearer, {"query": "q", "top_k": 31}),
        "foreign_group": (
            "post",
            "/v1/search",
            bearer,
            {"query": "q", "scope": {"group_ids": ["x"]}},
        ),
        "no_key": ("post", "/v1/search", {}, {"query": "q"}),
        "unknown_key": (
            "post",
            "/v1/search",
            {"Authorization": "Bearer rgr_0000000000000000.nope"},
            {"query": "q"},
        ),
        "write_only_key": (
            "post",
            "/v1/search",
            {"Authorization": f"Bearer {write_only}"},
            {"query": "q"},
        ),
        "not_acceptable": (
            "post",
            "/v1/search",
            {**bearer, "Accept": "application/xml"},
            {"query": "q"},
        ),
        "bad_chunk_id": ("get", "/v1/chunks/zzz", bearer, None),
        "answer_no_key": ("post", "/v1/answer", {}, {"query": "q"}),
        "answer_missing_query": ("post", "/v1/answer", bearer, {}),
        "answer_foreign_conversation": (
            "post",
            "/v1/answer",
            bearer,
            {"query": "q", "conversation_id": "00000000-0000-0000-0000-000000000001"},
        ),
        "unknown_route": ("get", "/v1/nope", bearer, None),
        "wrong_method": ("get", "/v1/search", bearer, None),
    }


def _send(client, method, path, headers, body):
    kw: dict = {"headers": headers}
    if isinstance(body, bytes):
        kw = {
            "content": body,
            "headers": {**headers, "Content-Type": "application/json"},
        }
    elif body is not None:
        kw["json"] = body
    return getattr(client, method)(path, **kw)


def test_every_error_uses_a_cataloged_code_with_its_status_and_trace(surface):
    client, ok, write_only, _ = surface
    seen = set()
    for name, (method, path, headers, body) in _cases(ok, write_only).items():
        r = _send(client, method, path, headers, body)
        assert r.status_code >= 400, name
        payload = r.json()
        code = payload["error"]
        assert code in ERROR_CATALOG, (name, code)
        assert r.status_code in ERROR_CATALOG[code][0], (name, code, r.status_code)
        if name not in ("unknown_route", "wrong_method"):
            # the bot correlates failures by trace id, also in auth errors
            assert payload["trace_id"] == r.headers["x-trace-id"], name
        seen.add(code)
    assert {
        "invalid_request",
        "forbidden_group",
        "invalid_api_key",
        "insufficient_scope",
        "not_acceptable",
        "conversation_not_found",
        "not_found",
        "method_not_allowed",
    } <= seen


def test_overload_is_distinguishable_and_tells_when_to_retry(surface):
    client, _, _, tight = surface
    headers = {"Authorization": f"Bearer {tight}"}
    replies = [
        client.post("/v1/search", headers=headers, json={"query": "q"})
        for _ in range(3)
    ]
    # no knowledge is a normal 200 (abstain), never an error
    assert [r.status_code for r in replies[:2]] == [200, 200]
    assert replies[0].json()["abstain"] is True
    limited = replies[2]
    assert limited.status_code in RETRY_AFTER_STATUSES
    assert limited.json()["error"] == "rate_limited"
    assert int(limited.headers["retry-after"]) >= 1
    assert limited.json()["trace_id"] == limited.headers["x-trace-id"]


def test_error_responses_never_echo_the_input(surface):
    client, ok, _, _ = surface
    secret = "SECRET-QUERY-TEXT"
    r = client.post(
        "/v1/search",
        headers={"Authorization": f"Bearer {ok}"},
        json={"query": secret, "top_k": "many"},
    )
    assert r.status_code == 422 and secret not in r.text and "many" not in r.text


def test_literal_codes_in_the_public_handlers_are_cataloged():
    """Static guard: a new failure("code", …) in search/answer must join the catalog."""
    found: set[str] = set()
    for name in ("search_api.py", "answer_api.py", "answer_decomposition.py"):
        for node in ast.walk(ast.parse((SRC / name).read_text())):
            if (
                isinstance(node, ast.Call)
                and getattr(node.func, "id", "") == "failure"
                and node.args
                and isinstance(node.args[0], ast.Constant)
            ):
                found.add(node.args[0].value)
    assert found and found <= set(ERROR_CATALOG), found - set(ERROR_CATALOG)


def test_catalog_and_degraded_markers_match_the_published_contract():
    spec = yaml.safe_load((ROOT / "docs/api/search.openapi.yaml").read_text())
    doc = (ROOT / "docs/api/errors.md").read_text()
    documented = set(re.findall(r"^\| `([a-z_]+)` \|", doc, re.M))
    assert documented == set(ERROR_CATALOG)
    contract = set(
        spec["components"]["schemas"]["SearchResponse"]["properties"]["degraded"][
            "items"
        ]["enum"]
    )
    runtime = set(
        SearchResponse.model_json_schema()["properties"]["degraded"]["items"]["enum"]
    )
    assert contract == runtime
