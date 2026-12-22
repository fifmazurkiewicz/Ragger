"""Faza B: real Bearer auth and ACL; requirements in owner phase plan/D-115."""

import json
import logging
import sqlite3

import pytest
from fastapi.testclient import TestClient
from openrouter_mock import openrouter_transport
from test_api_keys import PEPPER
from test_search_api import frames

from ragger.auth.keys import ApiKeyService
from ragger.cli import main as cli_main
from ragger.main import create_app
from ragger.search import Retrieval


@pytest.fixture
def authenticated(tmp_path, monkeypatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    service = ApiKeyService(tmp_path / "auth.sqlite", PEPPER)
    gid = service.create_group("SimplyBot documents", slug="simplybot")
    service.create_application("SimplyBot", [gid])
    key = service.create_key(app_name="SimplyBot", group_ids=[gid], scopes=["read"])

    class Empty:
        async def retrieve(self, *args, **kwargs):
            return Retrieval([], [], [])

    app = create_app()
    with TestClient(app) as client:
        client.app.state.api_keys = service
        client.app.state.search = Empty()
        yield client, service, key, gid
    service.close()


@pytest.mark.parametrize("sse", [False, True])
def test_bearer_key_search_and_d115_denial(authenticated, sse, caplog):
    client, service, key, gid = authenticated
    headers = {"Authorization": f"Bearer {key.key}"}
    if sse:
        headers["Accept"] = "text/event-stream"
    good = client.post("/v1/search", headers=headers, json={"query": "koszty konta"})
    assert good.status_code == 200
    result = frames(good.text)[-1][1] if sse else good.json()
    assert result["results"] == []
    with caplog.at_level(logging.WARNING):
        denied = client.post(
            "/v1/search",
            headers=headers,
            json={"query": "private query", "scope": {"group_ids": ["foreign"]}},
        )
    assert denied.status_code == 403
    record = next(r for r in caplog.records if r.name == "ragger.security")
    assert json.loads(record.getMessage()) == {
        "event": "forbidden_group",
        "principal_kind": "api_key",
        "principal_id": key.key_id,
        "requested_group_id": "foreign",
        "trace_id": denied.headers["x-trace-id"],
    }
    assert key.key not in caplog.text + denied.text
    assert "private query" not in caplog.text


@pytest.mark.parametrize(
    "header",
    [
        {},
        {"X-API-Key": "synthetic"},
        {"Authorization": "Basic synthetic"},
        {"Authorization": "Bearer invalid"},
    ],
)
def test_search_requires_bearer_without_local_fallback(authenticated, header):
    client, _, _, _ = authenticated
    response = client.post("/v1/search", json={"query": "q"}, headers=header)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_search_allows_local_r0_without_pepper(monkeypatch, tmp_path):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))

    class Empty:
        async def retrieve(self, *args, **kwargs):
            return Retrieval([], [], [])

    with TestClient(create_app()) as client:
        client.app.state.api_keys = None
        client.app.state.search = Empty()
        response = client.post("/v1/search", json={"query": "q"})
    assert response.status_code == 200
    assert response.json()["results"] == []


def test_search_scope_revocation_rate_and_untrusted_identity(authenticated):
    client, service, key, gid = authenticated
    writer = service.create_key(app_name="SimplyBot", group_ids=[gid], scopes=["write"])
    limited = service.create_key(
        app_name="SimplyBot", group_ids=[gid], scopes=["read"], rate_limit_per_minute=1
    )

    def call(token, **extra):
        return client.post(
            "/v1/search",
            json={"query": "q", **extra},
            headers={"Authorization": f"Bearer {token}"},
        )

    assert call(writer.key).status_code == 403
    assert call(key.key, owner_id="local").status_code == 422
    assert call(key.key, scope={"owner_id": "local"}).status_code == 422
    assert call(limited.key).status_code == 200
    denied = call(limited.key)
    assert denied.status_code == 429 and int(denied.headers["retry-after"]) > 0
    rotated = service.rotate_key(key.key_id)
    assert call(key.key).status_code == 401
    assert call(rotated.key).status_code == 200
    service.revoke_key(rotated.key_id)
    assert call(rotated.key).status_code == 401


def test_application_grants_persist_and_cannot_expand_key(tmp_path):
    from ragger.auth.keys import AuthError

    path = tmp_path / "db.sqlite"
    service = ApiKeyService(path, PEPPER)
    a = service.create_group("A", slug="simplybot")
    b = service.create_group("B", slug="other")
    service.create_application("SimplyBot", [a, b])
    key = service.create_key(app_name="SimplyBot", group_ids=[a], scopes=["read"])
    service.close()
    service = ApiKeyService(path, PEPPER)
    try:
        assert service.authenticate(key.key, "read").group_ids == {"simplybot"}
        service.set_application_groups("SimplyBot", [b])
        with pytest.raises(AuthError):
            service.authenticate(key.key, "read")
        with pytest.raises(ValueError):
            service.create_key(app_name="SimplyBot", group_ids=[a], scopes=["read"])
    finally:
        service.close()


def test_v2_migration_preserves_existing_key_binding(tmp_path):
    from ragger.auth.keys import hash_key
    from ragger.db.migrations import CONTRACTS

    path = tmp_path / "old.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript((CONTRACTS / "schema.sql").read_text())
    conn.executescript((CONTRACTS / "auth_schema.sql").read_text())
    token = "rgr_0123456789abcdef.synthetic-migration-key"
    conn.execute("INSERT INTO groups VALUES ('simplybot','SimplyBot','2026-01-01')")
    conn.execute(
        "INSERT INTO api_keys VALUES (?,?,?,?,?,?,?,?)",
        (
            "0123456789abcdef",
            "SimplyBot",
            hash_key(token, PEPPER),
            '["read"]',
            60,
            "2026-01-01",
            None,
            None,
        ),
    )
    conn.execute("INSERT INTO api_key_groups VALUES ('0123456789abcdef','simplybot')")
    conn.execute("PRAGMA user_version=2")
    conn.commit()
    conn.close()
    service = ApiKeyService(path, PEPPER)
    try:
        assert service.list_applications() == [("SimplyBot", ("simplybot",))]
        assert service.authenticate(token, "read").group_ids == {"simplybot"}
    finally:
        service.close()


def test_cli_simplybot_setup(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("RAGGER_API_KEY_PEPPER", PEPPER)
    assert cli_main(["group", "create", "SimplyBot", "--slug", "simplybot"]) == 0
    assert capsys.readouterr().out.strip() == "simplybot"
    assert cli_main(["app", "create", "SimplyBot", "--group", "simplybot"]) == 0
    assert cli_main(["key", "create", "--app", "SimplyBot", "--scope", "read"]) == 0
    output = capsys.readouterr().out
    token = next(
        line.split(": ", 1)[1]
        for line in output.splitlines()
        if line.startswith("key: ")
    )
    assert cli_main(["app", "list"]) == 0
    assert cli_main(["key", "list"]) == 0
    listing = capsys.readouterr().out
    assert "SimplyBot" in listing and "simplybot" in listing and token not in listing
    service = ApiKeyService(tmp_path / "sqlite" / "ragger.db", PEPPER)
    try:
        principal = service.authenticate(token, "read")
        assert principal.group_ids == {"simplybot"} and principal.scopes == {"read"}
    finally:
        service.close()


def test_search_openapi_bearer_contract():
    from pathlib import Path

    import yaml

    contract = yaml.safe_load(
        (Path(__file__).parents[2] / "docs/api/search.openapi.yaml").read_text()
    )
    runtime = create_app().openapi()
    operation = runtime["paths"]["/v1/search"]["post"]
    assert operation["security"] == contract["security"] == [{"ApiKeyBearer": []}]
    for name in ("type", "scheme"):
        assert (
            runtime["components"]["securitySchemes"]["ApiKeyBearer"][name]
            == contract["components"]["securitySchemes"]["ApiKeyBearer"][name]
        )
    assert {"200", "400", "401", "403", "406", "429", "503"} <= set(
        operation["responses"]
    )
    assert (
        "Authorization"
        not in runtime["components"]["schemas"]["SearchRequest"]["properties"]
    )


@pytest.mark.integration
@pytest.mark.parametrize("degraded", [False, True])
def test_bearer_search_real_qdrant_isolates_application_groups(
    server_url, tmp_path, degraded, caplog
):
    import asyncio
    from uuid import uuid4

    import httpx
    from qdrant_client import AsyncQdrantClient
    from test_bm25 import tokenizer
    from test_qdrant import chunk

    from ragger.bm25 import PolishBM25
    from ragger.decisions import OpenRouterDecisions
    from ragger.embeddings import OpenRouterEmbeddings
    from ragger.indexing import TextChunkIndexer
    from ragger.search import SearchPipeline

    async def scenario():
        service = ApiKeyService(tmp_path / "auth.sqlite", PEPPER)
        group = service.create_group("SimplyBot", slug="simplybot")
        key = service.create_key(
            app_name="SimplyBot", group_ids=[group], scopes=["read"]
        )
        client = AsyncQdrantClient(url=server_url)
        visible = chunk("alice", ("simplybot",))
        # Enough foreign hits to expose applying ACL after top-k instead of in Qdrant.
        foreign = [chunk("local", ("foreign",)) for _ in range(65)]
        private = chunk("local", ())
        app = create_app()
        app.state.api_keys = service
        async with httpx.AsyncClient(transport=openrouter_transport()) as http:
            runtime_key = "" if degraded else "fake"
            index_embeddings = OpenRouterEmbeddings(http, "fake")
            search_embeddings = OpenRouterEmbeddings(http, runtime_key)
            client_d = OpenRouterDecisions(http, runtime_key)
            bm25 = PolishBM25(tmp_path / "terms", nlp=tokenizer())
            index = TextChunkIndexer(client, index_embeddings, bm25)
            index.collection_name = "test_auth_" + uuid4().hex
            app.state.search = SearchPipeline(index, bm25, search_embeddings, client_d)
            try:
                await index.provision()
                await index.index_chunks(foreign + [visible, private])
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://test"
                ) as api:
                    headers = {"Authorization": f"Bearer {key.key}"}
                    for media in ("application/json", "text/event-stream"):
                        r = await api.post(
                            "/v1/search?debug=true",
                            headers=headers | {"Accept": media},
                            json={"query": "text"},
                        )
                        assert r.status_code == 200
                        data = (
                            r.json()
                            if media == "application/json"
                            else frames(r.text)[-1][1]
                        )
                        assert [hit["chunk_id"] for hit in data["results"]] == [
                            str(visible.chunk_id)
                        ]
                        for stage in ("bm25", "knn", "rrf"):
                            assert {p["chunk_id"] for p in data["trace"][stage]} <= {
                                str(visible.chunk_id)
                            }
                        narrowed = await api.post(
                            "/v1/search",
                            headers=headers | {"Accept": media},
                            json={
                                "query": "text",
                                "scope": {"doc_ids": [str(private.doc_id)]},
                            },
                        )
                        result = (
                            narrowed.json()
                            if media == "application/json"
                            else frames(narrowed.text)[-1][1]
                        )
                        assert result["results"] == []
                        denied = await api.post(
                            "/v1/search",
                            headers=headers | {"Accept": media},
                            json={
                                "query": "private-question",
                                "scope": {"group_ids": ["foreign"]},
                            },
                        )
                        assert denied.status_code == 403
                    # Changing app grants revokes access, key not reissued.
                    other = service.create_group("Other", slug="other")
                    service.set_application_groups("SimplyBot", [other])
                    assert (
                        await api.post(
                            "/v1/search", headers=headers, json={"query": "text"}
                        )
                    ).status_code == 403
            finally:
                await client.delete_collection(index.collection_name)
                await client.close()
                service.close()
        records = [
            json.loads(r.getMessage())
            for r in caplog.records
            if r.name == "ragger.security"
        ]
        assert len(records) == 2 and all(
            r["principal_id"] == key.key_id and r["principal_kind"] == "api_key"
            for r in records
        )
        assert key.key not in caplog.text and "private-question" not in caplog.text

    asyncio.run(scenario())
