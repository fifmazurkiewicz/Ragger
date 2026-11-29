"""Admin API: session gate, groups/keys contract, runtime OpenAPI paths."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from ragger.auth.keys import ApiKeyService
from ragger.main import create_app

PEPPER = "test-pepper-0123456789abcdef0123456789abcdef"
SESSION = "integration-admin-session-token"


@pytest.fixture()
def admin_env(tmp_path: Path):
    service = ApiKeyService(tmp_path / "admin.sqlite", PEPPER)
    app = create_app()
    app.state.api_keys = service
    app.state.admin_session_secret = SESSION
    app.state.api_key_rotation_grace_seconds = 300
    client = TestClient(app)
    try:
        yield client, service
    finally:
        service.close()


def _session(client: TestClient) -> None:
    client.cookies.set("ragger_session", SESSION)


def test_admin_requires_session(admin_env: tuple[TestClient, ApiKeyService]) -> None:
    client, _ = admin_env
    assert client.get("/v1/admin/groups").status_code == 401
    assert client.get("/v1/admin/groups").json()["error"] == "unauthorized"


def test_admin_unavailable_without_key_service(tmp_path: Path) -> None:
    app = create_app()
    app.state.admin_session_secret = SESSION
    client = TestClient(app)
    client.cookies.set("ragger_session", SESSION)
    assert client.get("/v1/admin/groups").status_code == 503


def test_group_and_application_flow(
    admin_env: tuple[TestClient, ApiKeyService],
) -> None:
    client, _ = admin_env
    _session(client)
    created = client.post("/v1/admin/groups", json={"name": "support"})
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "support" and body["group_id"]
    dup = client.post("/v1/admin/groups", json={"name": "support"})
    assert dup.status_code == 409 and dup.json()["error"] == "group_exists"
    groups = client.get("/v1/admin/groups")
    assert groups.status_code == 200 and len(groups.json()["items"]) == 1
    gid = body["group_id"]
    issued = client.post(
        "/v1/admin/keys",
        json={"app_name": "SimplyBot", "group_ids": [gid], "scopes": ["read"]},
    )
    assert issued.status_code == 201
    payload = issued.json()
    assert payload["key"].startswith("rgr_") and payload["app_name"] == "SimplyBot"
    secret_in_list = client.get("/v1/admin/keys").json()["items"]
    assert all("key" not in item for item in secret_in_list)
    apps = client.get("/v1/admin/applications").json()["items"]
    assert len(apps) == 1 and apps[0]["active_keys"] == 1
    assert {g["group_id"] for g in apps[0]["groups"]} == {gid}


def test_set_key_groups_fail_closed(
    admin_env: tuple[TestClient, ApiKeyService],
) -> None:
    client, service = admin_env
    _session(client)
    a = service.create_group("a")
    b = service.create_group("b")
    issued = service.create_key(app_name="app", group_ids=[a], scopes=["read"])
    ok = client.put(
        f"/v1/admin/keys/{issued.key_id}/groups",
        json={"group_ids": [a, b]},
    )
    assert ok.status_code == 200
    assert set(ok.json()["group_ids"]) == {a, b}
    empty = client.put(
        f"/v1/admin/keys/{issued.key_id}/groups",
        json={"group_ids": []},
    )
    assert empty.status_code == 422
    unknown = client.put(
        f"/v1/admin/keys/{issued.key_id}/groups",
        json={"group_ids": ["missing-group-id"]},
    )
    assert unknown.status_code == 404 and unknown.json()["error"] == "unknown_group"


def test_create_key_unknown_group(admin_env: tuple[TestClient, ApiKeyService]) -> None:
    client, _ = admin_env
    _session(client)
    r = client.post(
        "/v1/admin/keys",
        json={"app_name": "x", "group_ids": ["nope"]},
    )
    assert r.status_code == 404 and r.json()["error"] == "unknown_group"


def test_revoke_and_rotate(admin_env: tuple[TestClient, ApiKeyService]) -> None:
    client, service = admin_env
    _session(client)
    gid = service.create_group("g")
    issued = service.create_key(app_name="r", group_ids=[gid], scopes=["read"])
    rotate = client.post(f"/v1/admin/keys/{issued.key_id}/rotate", json={})
    assert rotate.status_code == 201 and "key" in rotate.json()
    revoke = client.post(f"/v1/admin/keys/{issued.key_id}/revoke")
    assert revoke.status_code == 204
    missing = client.post("/v1/admin/keys/0000000000000000/revoke")
    assert missing.status_code == 404


def test_admin_openapi_runtime_paths_and_session_scheme() -> None:
    contract = yaml.safe_load(
        (Path(__file__).parents[2] / "docs/api/admin.openapi.yaml").read_text()
    )
    runtime = create_app().openapi()
    for path in contract["paths"]:
        assert path in runtime["paths"], path
    scheme = runtime["components"]["securitySchemes"]["session"]
    assert scheme["type"] == "apiKey" and scheme["in"] == "cookie"
    assert scheme["name"] == "ragger_session"
