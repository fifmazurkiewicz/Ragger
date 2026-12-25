"""API-04: every endpoint is classified, and the classification is enforced.

A new route fails `test_every_route_is_classified` until someone decides whether it is
public, needs a read/write key or an admin session; the other tests then prove the
decision is actually enforced (no credentials, wrong scope, key used as admin)."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from test_api_keys import PEPPER

from ragger.auth.keys import ApiKeyService
from ragger.main import create_app

READ, WRITE, GROUPS, SESSION, PUBLIC = "read", "write", "groups", "session", "public"
LOGS = "logs_or_session"

# (METHOD, path) -> what the caller must present.
CLASSIFICATION: dict[tuple[str, str], str] = {
    ("POST", "/v1/admin/login"): PUBLIC,  # it is how a session is obtained
    ("POST", "/v1/admin/logout"): PUBLIC,
    ("POST", "/v1/auth/login"): PUBLIC,
    ("POST", "/v1/auth/logout"): PUBLIC,
    ("GET", "/v1/auth/me"): SESSION,
    ("POST", "/v1/auth/change-password"): SESSION,
    ("GET", "/v1/admin/applications"): SESSION,
    ("GET", "/v1/admin/groups"): SESSION,
    ("POST", "/v1/admin/groups"): SESSION,
    ("GET", "/v1/admin/keys"): SESSION,
    ("POST", "/v1/admin/keys"): SESSION,
    ("PUT", "/v1/admin/keys/{key_id}/groups"): SESSION,
    ("GET", "/v1/admin/audit"): SESSION,
    ("GET", "/v1/admin/logs"): LOGS,
    ("GET", "/v1/admin/logs/stream"): LOGS,
    ("POST", "/v1/admin/keys/{key_id}/revoke"): SESSION,
    ("POST", "/v1/admin/keys/{key_id}/rotate"): SESSION,
    ("GET", "/v1/admin/users"): SESSION,
    ("POST", "/v1/admin/users"): SESSION,
    ("POST", "/v1/admin/users/{user_id}/password"): SESSION,
    ("GET", "/v1/admin/groups/{group_id}/members"): SESSION,
    ("PUT", "/v1/admin/groups/{group_id}/members/{user_id}"): SESSION,
    ("DELETE", "/v1/admin/groups/{group_id}/members/{user_id}"): SESSION,
    ("GET", "/v1/admin/prompts"): SESSION,
    ("GET", "/v1/admin/prompts/{name}"): SESSION,
    ("PUT", "/v1/admin/prompts/{name}"): SESSION,
    ("DELETE", "/v1/admin/prompts/{name}"): SESSION,
    ("GET", "/v1/admin/quality/smoke-reports"): SESSION,
    ("POST", "/v1/admin/quality/smoke-run"): SESSION,
    ("POST", "/v1/search"): READ,
    ("POST", "/v1/simplybot/search"): READ,
    ("GET", "/v1/chunks/{chunk_id}"): READ,
    ("POST", "/v1/answer"): READ,
    ("POST", "/mcp"): READ,
    ("GET", "/v1/conversations"): READ,
    ("POST", "/v1/conversations"): READ,
    ("GET", "/v1/conversations/{conversation_id}"): READ,
    ("DELETE", "/v1/conversations/{conversation_id}"): READ,
    ("GET", "/v1/documents"): READ,
    ("GET", "/v1/documents/{doc_id}"): READ,
    ("GET", "/v1/documents/{doc_id}/chunks"): READ,
    ("GET", "/v1/documents/{doc_id}/ingest"): READ,
    ("GET", "/v1/jobs/{job_id}"): READ,
    ("GET", "/v1/jobs/{job_id}/events"): READ,
    ("POST", "/v1/documents"): WRITE,
    ("PUT", "/v1/documents/{doc_id}"): WRITE,
    ("DELETE", "/v1/documents/{doc_id}"): WRITE,
    ("POST", "/v1/documents/{doc_id}/restore"): WRITE,
    ("POST", "/v1/jobs/{job_id}/cancel"): WRITE,
    ("POST", "/v1/records"): WRITE,
    ("GET", "/v1/groups"): GROUPS,
    ("POST", "/v1/groups"): GROUPS,
    ("DELETE", "/v1/groups/{group_id}"): GROUPS,
    ("DELETE", "/v1/admin/groups/{group_id}"): SESSION,
}
SECURITY_SCHEME = {
    READ: "ApiKeyBearer",
    WRITE: "ApiKeyBearer",
    GROUPS: "ApiKeyBearer",
    SESSION: "session",
}


@pytest.fixture()
def secured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("RAGGER_API_KEY_PEPPER", raising=False)
    service = ApiKeyService(tmp_path / "auth.sqlite", PEPPER)
    gid = service.create_group("audit", slug="audit")
    service.create_application("Audit", [gid])
    keys = {
        scope: service.create_key(app_name="Audit", group_ids=[gid], scopes=[scope])
        for scope in ("read", "write", "groups", "logs")
    }
    with TestClient(create_app()) as client:
        client.app.state.api_keys = service
        yield client, keys
    service.close()


def concrete(path: str) -> str:
    return (
        path.replace("{key_id}", "0" * 16)
        .replace("{doc_id}", str(uuid4()))
        .replace("{job_id}", str(uuid4()))
        .replace("{conversation_id}", str(uuid4()))
        .replace("{user_id}", str(uuid4()))
        .replace("{name}", "answer")
    )


def call(client: TestClient, method: str, path: str, headers=None):
    return client.request(
        method,
        concrete(path),
        headers=headers or {},
        json={} if method != "GET" else None,
    )


def operations(client: TestClient) -> dict[tuple[str, str], dict]:
    spec = client.app.openapi()["paths"]
    return {
        (method.upper(), path): op
        for path, ops in spec.items()
        for method, op in ops.items()
    }


def of_kind(*kinds: str) -> list[tuple[str, str]]:
    return sorted(k for k, v in CLASSIFICATION.items() if v in kinds)


def test_every_route_is_classified(secured):
    client, _ = secured
    actual = operations(client)
    assert set(actual) == set(CLASSIFICATION), (
        "unclassified: "
        f"{sorted(set(actual) - set(CLASSIFICATION))}; "
        f"gone: {sorted(set(CLASSIFICATION) - set(actual))}"
    )
    for key, kind in CLASSIFICATION.items():
        declared = actual[key].get("security")
        if kind == PUBLIC:
            assert not declared, key
        else:
            expected = (
                [{"ApiKeyBearer": []}, {"session": []}]
                if kind == LOGS
                else [{SECURITY_SCHEME[kind]: []}]
            )
            assert declared == expected, key


@pytest.mark.parametrize("method,path", of_kind(READ, WRITE, GROUPS, SESSION, LOGS))
def test_no_credentials_is_401_everywhere(secured, method, path):
    client, _ = secured
    for headers in (None, {"Authorization": "Bearer not-a-real-key"}):
        response = call(client, method, path, headers)
        assert response.status_code == 401, (method, path, response.text[:200])


@pytest.mark.parametrize("method,path", of_kind(LOGS))
@pytest.mark.parametrize("scope", ["read", "write", "groups"])
def test_only_the_logs_scope_reads_logs(secured, method, path, scope):
    client, keys = secured
    response = call(
        client, method, path, {"Authorization": f"Bearer {keys[scope].key}"}
    )
    assert response.status_code == 403, (method, path, response.text[:200])


@pytest.mark.parametrize("method,path", of_kind(WRITE))
def test_read_only_key_cannot_write(secured, method, path):
    client, keys = secured
    response = call(
        client, method, path, {"Authorization": f"Bearer {keys['read'].key}"}
    )
    assert response.status_code == 403, (method, path, response.text[:200])


@pytest.mark.parametrize("method,path", of_kind(GROUPS))
@pytest.mark.parametrize("scope", ["read", "write"])
def test_key_without_groups_scope_cannot_manage_groups(secured, method, path, scope):
    client, keys = secured
    response = call(
        client, method, path, {"Authorization": f"Bearer {keys[scope].key}"}
    )
    assert response.status_code == 403, (method, path, response.text[:200])


@pytest.mark.parametrize("method,path", of_kind(READ))
def test_write_only_key_cannot_read(secured, method, path):
    client, keys = secured
    response = call(
        client, method, path, {"Authorization": f"Bearer {keys['write'].key}"}
    )
    assert response.status_code == 403, (method, path, response.text[:200])


@pytest.mark.parametrize(
    "scope,kinds", [("read", (READ,)), ("write", (WRITE,)), ("groups", (GROUPS,))]
)
def test_matching_scope_passes_the_gate(secured, scope, kinds):
    client, keys = secured
    headers = {"Authorization": f"Bearer {keys[scope].key}"}
    for method, path in of_kind(*kinds):
        response = call(client, method, path, headers)
        assert response.status_code not in (401, 403), (method, path)


@pytest.mark.parametrize("method,path", of_kind(SESSION))
def test_an_api_key_is_not_an_admin_session(secured, method, path):
    client, keys = secured
    for scope in ("read", "write"):
        headers = {"Authorization": f"Bearer {keys[scope].key}"}
        assert call(client, method, path, headers).status_code == 401, (method, path)
