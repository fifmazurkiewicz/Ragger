"""F2: one ACL rule for a user session and an API key (docs/acl.md).

A session holds its private catalog plus its memberships; a key holds only its own
groups. Naming any other group is the same denial everywhere: 403 plus one
`ragger.security` record `forbidden_group`, before retrieval, LLM or storage."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_api_keys import PEPPER
from test_ingest_api import MINIMAL_PDF

from ragger.auth.acl import document_visible
from ragger.auth.keys import ApiKeyService, Principal
from ragger.db.users import UserStore
from ragger.main import create_app
from ragger.search import Retrieval

PASSWORD = "correct horse battery"


class Recorder:
    def __init__(self) -> None:
        self.calls = 0

    async def retrieve(self, query, principal, scope=None, **kwargs):
        self.calls += 1
        return Retrieval([], [], [])


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("RAGGER_API_KEY_PEPPER", raising=False)
    path = tmp_path / "auth.sqlite"
    service = ApiKeyService(path, PEPPER)
    store = UserStore(path)
    mine = service.create_group("Mine", slug="mine")
    service.create_group("Other", slug="other")
    key = service.create_key(app_name="App", group_ids=[mine], scopes=["read", "write"])
    user = store.create_user("alice", PASSWORD, "user")
    store.add_member(mine, user.id)
    bob = store.create_user("bob", PASSWORD, "user")
    recorder = Recorder()
    with TestClient(create_app()) as client:
        client.app.state.api_keys = service
        client.app.state.user_store = store
        client.app.state.search = recorder
        yield {
            "client": client,
            "recorder": recorder,
            "session": {"Cookie": f"ragger_session={store.create_session(user.id)}"},
            "key": {"Authorization": f"Bearer {key.key}"},
            "secret": key.key,
            "user_id": user.id,
            "bob_id": bob.id,
        }
    store.close()
    service.close()


def _search(env, auth: str, group: str):
    return env["client"].post(
        "/v1/search",
        json={"query": "private question", "scope": {"group_ids": [group]}},
        headers=env[auth],
    )


def _answer(env, auth: str, group: str):
    return env["client"].post(
        "/v1/answer",
        json={"query": "private question", "scope": {"group_ids": [group]}},
        headers=env[auth],
    )


def _upload(env, auth: str, group: str):
    return env["client"].post(
        "/v1/documents",
        files=[("files[]", ("x.pdf", MINIMAL_PDF, "application/pdf"))],
        data={"target": f"group:{group}"},
        headers=env[auth],
    )


def _security_records(caplog) -> list[dict]:
    return [
        json.loads(r.getMessage())
        for r in caplog.records
        if r.name == "ragger.security"
    ]


@pytest.mark.parametrize("auth, kind", [("session", "user"), ("key", "api_key")])
@pytest.mark.parametrize(
    "call, code",
    [
        (_search, "forbidden_group"),
        (_answer, "forbidden_group"),
        (_upload, "target_forbidden"),
    ],
)
def test_foreign_group_is_one_denial_for_session_and_key(
    env, caplog, auth, kind, call, code
) -> None:
    with caplog.at_level(logging.WARNING, logger="ragger.security"):
        denied = call(env, auth, "other")
    assert denied.status_code == 403, denied.text
    assert denied.json()["error"] == code
    records = _security_records(caplog)
    assert len(records) == 1
    assert records[0]["event"] == "forbidden_group"
    assert records[0]["principal_kind"] == kind
    assert records[0]["requested_group_id"] == "other"
    assert env["recorder"].calls == 0  # denied before retrieval
    leaked = caplog.text + denied.text
    assert env["secret"] not in leaked and "private question" not in leaked


@pytest.mark.parametrize("auth", ["session", "key"])
def test_held_group_passes_for_session_and_key(env, auth) -> None:
    assert _search(env, auth, "mine").status_code == 200


def test_private_catalog_belongs_only_to_its_own_session(env, caplog) -> None:
    own, other = f"user:{env['user_id']}", f"user:{env['bob_id']}"
    assert _search(env, "session", own).status_code == 200
    with caplog.at_level(logging.WARNING, logger="ragger.security"):
        assert _search(env, "session", other).status_code == 403
        assert _search(env, "key", own).status_code == 403
    assert [r["requested_group_id"] for r in _security_records(caplog)] == [other, own]


def test_catalog_visibility_matches_the_rule() -> None:
    alice = Principal(
        kind="user",
        id="a",
        owner_id=None,
        group_ids=frozenset({"mine", "user:a"}),
    )
    key = Principal(
        kind="api_key", id="k", owner_id=None, group_ids=frozenset({"mine"})
    )
    local = Principal(kind="local", id="local", owner_id="local", group_ids=frozenset())
    cases = {
        ("local", ("user:a",)): (True, False, False),  # private: only its own user
        ("local", ("user:b",)): (False, False, False),  # someone else's private
        ("local", ("mine",)): (True, True, True),  # shared group (local: owner)
        ("local", ("other",)): (False, False, True),  # foreign group
        ("local", ()): (False, False, True),  # legacy R0 document: local only
    }
    for (owner, groups), expected in cases.items():
        got = tuple(document_visible(p, owner, groups) for p in (alice, key, local))
        assert got == expected, (groups, got)
