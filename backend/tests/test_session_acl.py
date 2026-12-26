"""AUTH-05: a logged-in user (cookie session) searches with the groups of their
memberships, on the same ACL path as an API key (only held groups, else 403)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_api_keys import PEPPER

from ragger.auth.keys import ApiKeyService
from ragger.db.users import UserStore
from ragger.main import create_app
from ragger.search import Retrieval

PASSWORD = "correct horse battery"
COOKIE = "ragger_session"


class Recorder:
    """Stands in for the search pipeline and remembers the principal it was given."""

    def __init__(self) -> None:
        self.principals: list = []

    async def retrieve(self, query, principal, scope=None, **kwargs):
        self.principals.append(principal)
        return Retrieval([], [], [])


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("RAGGER_API_KEY_PEPPER", raising=False)
    path = tmp_path / "auth.sqlite"
    service = ApiKeyService(path, PEPPER)
    store = UserStore(path)
    simplybot = service.create_group("SimplyBot", slug="simplybot")
    other = service.create_group("Other", slug="other")
    service.create_application("SimplyBot", [simplybot])
    key = service.create_key(
        app_name="SimplyBot", group_ids=[simplybot], scopes=["read"]
    )
    recorder = Recorder()
    with TestClient(create_app()) as client:
        client.app.state.api_keys = service
        client.app.state.user_store = store
        client.app.state.search = recorder
        yield client, store, recorder, key, simplybot, other
    store.close()
    service.close()


def session_for(store: UserStore, login: str, role: str = "user") -> tuple[str, str]:
    user = store.create_user(login, PASSWORD, role)
    return user.id, store.create_session(user.id)


def cookie(token: str | None) -> dict[str, str]:
    return {"Cookie": f"{COOKIE}={token}"} if token else {}


def search(client: TestClient, token: str | None, **body):
    return client.post("/v1/search", json={"query": "q", **body}, headers=cookie(token))


def test_member_session_searches_with_membership_groups(env) -> None:
    client, store, recorder, _, simplybot, other = env
    user_id, token = session_for(store, "alice")
    store.add_member(simplybot, user_id)
    store.add_member(other, user_id)
    assert search(client, token).status_code == 200
    principal = recorder.principals[-1]
    assert principal.kind == "user" and principal.id == user_id
    assert principal.owner_id is None  # groups only, nothing implicitly owned
    # memberships + the user's own private catalog scope (target=owner uploads)
    assert principal.group_ids == ("other", "simplybot", f"user:{user_id}")


def test_session_scope_is_limited_to_held_groups(env, caplog) -> None:
    client, store, recorder, _, simplybot, _ = env
    user_id, token = session_for(store, "alice")
    store.add_member(simplybot, user_id)
    assert search(client, token, scope={"group_ids": ["simplybot"]}).status_code == 200
    denied = search(client, token, scope={"group_ids": ["other"]})
    assert denied.status_code == 403 and denied.json()["error"] == "forbidden_group"
    assert len(recorder.principals) == 1  # the denied request never reached retrieval


def test_user_without_memberships_sees_no_groups(env) -> None:
    client, store, recorder, *_ = env
    user_id, token = session_for(store, "alice")
    assert search(client, token).status_code == 200
    assert recorder.principals[-1].group_ids == (f"user:{user_id}",)
    assert search(client, token, scope={"group_ids": ["simplybot"]}).status_code == 403


def test_admin_role_searches_a_group_without_membership(env) -> None:
    client, store, recorder, *_ = env
    admin_id, token = session_for(store, "root", role="admin")
    response = search(client, token, scope={"group_ids": ["other"]})
    assert response.status_code == 200
    principal = recorder.principals[-1]
    # every group + own private catalog; still a user, not the unfiltered admin
    assert principal.kind == "user" and principal.id == admin_id
    assert principal.group_ids == ("other", "simplybot", f"user:{admin_id}")


def test_admin_role_cannot_search_another_private_catalog(env) -> None:
    client, store, recorder, *_ = env
    alice_id, _ = session_for(store, "alice")
    _, token = session_for(store, "root", role="admin")
    denied = search(client, token, scope={"group_ids": [f"user:{alice_id}"]})
    assert denied.status_code == 403 and denied.json()["error"] == "forbidden_group"
    assert recorder.principals == []


def test_api_key_without_the_group_stays_forbidden(env) -> None:
    client, _, recorder, key, *_ = env
    denied = client.post(
        "/v1/search",
        json={"query": "q", "scope": {"group_ids": ["other"]}},
        headers={"Authorization": f"Bearer {key.key}"},
    )
    assert denied.status_code == 403 and denied.json()["error"] == "forbidden_group"
    assert recorder.principals == []


def test_membership_changes_apply_on_the_next_request(env) -> None:
    client, store, recorder, _, simplybot, _ = env
    user_id, token = session_for(store, "alice")
    store.add_member(simplybot, user_id)
    assert search(client, token, scope={"group_ids": ["simplybot"]}).status_code == 200
    store.remove_member(simplybot, user_id)
    assert search(client, token, scope={"group_ids": ["simplybot"]}).status_code == 403


@pytest.mark.parametrize("cookie", [None, "", "not-a-session"])
def test_no_valid_session_is_401(env, cookie) -> None:
    client, store, *_ = env
    client.app.state.admin_session_secret = "dev-admin-secret"  # not a user account
    response = search(client, cookie)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_dev_admin_session_searches_with_full_access(env) -> None:
    client, _, recorder, *_ = env
    client.app.state.admin_session_secret = "dev-admin-secret"

    response = search(client, "dev-admin-secret")

    assert response.status_code == 200
    assert "set-cookie" not in response.headers
    principal = recorder.principals[-1]
    assert principal.kind == "admin"
    assert principal.owner_id is None
    assert principal.group_ids == ()


def test_wrong_dev_admin_secret_is_stale_session(env) -> None:
    client, *_ = env
    client.app.state.admin_session_secret = "expected-secret"

    response = search(client, "wrong-secret")

    assert response.status_code == 401
    assert response.json()["error"] == "invalid_session"
    assert "max-age=0" in response.headers["set-cookie"].lower()


def test_expired_session_is_401(env) -> None:
    client, store, *_ = env
    user = store.create_user("alice", PASSWORD, "user")
    token = store.create_session(user.id, ttl_seconds=-1)
    assert search(client, token).status_code == 401


def test_bearer_takes_precedence_and_never_falls_back_to_the_cookie(env) -> None:
    client, store, recorder, key, simplybot, other = env
    user_id, token = session_for(store, "alice")
    store.add_member(other, user_id)
    good = client.post(
        "/v1/search",
        json={"query": "q"},
        headers={"Authorization": f"Bearer {key.key}", **cookie(token)},
    )
    assert good.status_code == 200
    assert recorder.principals[-1].kind == "api_key"
    assert recorder.principals[-1].group_ids == ("simplybot",)
    bad = client.post(
        "/v1/search",
        json={"query": "q"},
        headers={"Authorization": "Bearer invalid", **cookie(token)},
    )
    assert bad.status_code == 401


def test_open_local_mode_ignores_sessions(env) -> None:
    client, store, recorder, *_ = env
    client.app.state.api_keys = None  # no pepper: local R0 stays as it was
    user_id, token = session_for(store, "alice")
    assert search(client, token).status_code == 200
    assert recorder.principals[-1].kind == "local"


def test_answer_uses_the_same_session_acl(env) -> None:
    client, store, recorder, _, simplybot, _ = env
    user_id, token = session_for(store, "alice")
    store.add_member(simplybot, user_id)
    ok = client.post(
        "/v1/answer",
        json={"query": "q", "scope": {"group_ids": ["simplybot"]}},
        headers=cookie(token),
    )
    assert ok.status_code == 200
    assert recorder.principals[-1].group_ids == ("simplybot", f"user:{user_id}")
    denied = client.post(
        "/v1/answer",
        json={"query": "q", "scope": {"group_ids": ["other"]}},
        headers=cookie(token),
    )
    assert denied.status_code == 403
    assert client.post("/v1/answer", json={"query": "q"}).status_code == 401


def test_search_openapi_still_declares_only_the_bearer_scheme(env) -> None:
    client, *_ = env
    operation = client.app.openapi()["paths"]["/v1/search"]["post"]
    assert operation["security"] == [{"ApiKeyBearer": []}]
