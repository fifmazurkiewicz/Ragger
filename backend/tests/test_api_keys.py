"""AUTH-01/AUTH-06: groups, API keys, principal. Expected behavior from D-12 and
docs/r0-contracts.md (ACL), not from the implementation."""

from __future__ import annotations

import logging
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

import ragger.auth.keys as keys_mod
from ragger.auth.deps import require_api_key
from ragger.auth.keys import (
    ApiKeyService,
    AuthError,
    ConfigError,
    FailureLimiter,
    Principal,
    RateLimiter,
)
from ragger.cli import main as cli_main
from ragger.db.store import IngestStore

PEPPER = "test-pepper-0123456789abcdef0123456789abcdef"


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture()
def clock() -> Clock:
    return Clock()


@pytest.fixture()
def svc(tmp_path: Path, clock: Clock):
    service = ApiKeyService(
        tmp_path / "db.sqlite",
        PEPPER,
        RateLimiter(clock),
        FailureLimiter(max_failures=4, clock=clock),
    )
    yield service
    service.close()


def _key(svc: ApiKeyService, scopes=("read",), groups=("g1",), limit=60):
    ids = [svc.create_group(g) for g in groups]
    return svc.create_key(
        app_name="simplybot-" + "-".join(groups),
        group_ids=ids,
        scopes=list(scopes),
        rate_limit_per_minute=limit,
    ), ids


def test_valid_key_gives_api_key_principal_with_its_groups(svc: ApiKeyService) -> None:
    issued, ids = _key(svc, groups=("a", "b"))
    p = svc.authenticate(issued.key, "read")
    assert (p.kind, p.id, p.owner_id) == ("api_key", issued.key_id, None)
    assert p.group_ids == frozenset(ids)


def test_principal_acl_matches_contract(svc: ApiKeyService) -> None:
    issued, ids = _key(svc)
    p = svc.authenticate(issued.key, "read")
    assert p.can_access("someone", [ids[0], "other"])  # group intersection
    assert not p.can_access("someone", ["other"])  # foreign group
    assert not p.can_access("local", [])  # a key owns no documents, even "local"
    assert not p.can_access("someone", [])  # no ACL fields -> no access


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "garbage",
        "rgr_",
        "rgr_0000000000000000.",
        "rgr_0000000000000000.nope",
        "rgr_zz.x",
    ],
)
def test_unknown_or_malformed_key_denied(svc: ApiKeyService, bad: str) -> None:
    with pytest.raises(AuthError) as e:
        svc.authenticate(bad, "read")
    assert e.value.code == "invalid_key"


def test_right_id_wrong_secret_denied(svc: ApiKeyService) -> None:
    issued, _ = _key(svc)
    with pytest.raises(AuthError) as e:
        svc.authenticate(
            issued.key[:-1] + ("A" if issued.key[-1] != "A" else "B"), "read"
        )
    assert e.value.code == "invalid_key"


def test_revoked_key_denied_and_revoke_is_idempotent(svc: ApiKeyService) -> None:
    issued, _ = _key(svc)
    svc.authenticate(issued.key, "read")
    assert svc.revoke_key(issued.key_id) is True
    assert svc.revoke_key(issued.key_id) is False
    with pytest.raises(AuthError) as e:
        svc.authenticate(issued.key, "read")
    assert e.value.code == "revoked"


def test_missing_scope_denied(svc: ApiKeyService) -> None:
    issued, _ = _key(svc, scopes=("read",))
    with pytest.raises(AuthError) as e:
        svc.authenticate(issued.key, "write")
    assert e.value.code == "insufficient_scope"
    writer, _ = _key(svc, scopes=("write",), groups=("w",))
    assert svc.authenticate(writer.key, "write").scopes == frozenset({"write"})


def test_invalid_scope_rejected_at_creation(svc: ApiKeyService) -> None:
    gid = svc.create_group("g")
    for scopes in (["admin"], []):
        with pytest.raises(ValueError):
            svc.create_key(app_name="a", group_ids=[gid], scopes=scopes)


def test_rotation_replaces_key_and_keeps_binding(svc: ApiKeyService) -> None:
    old, ids = _key(svc, scopes=("read", "write"), limit=7)
    new = svc.rotate_key(old.key_id)
    assert new is not None and new.key != old.key
    with pytest.raises(AuthError) as e:
        svc.authenticate(old.key, "read")
    assert e.value.code == "revoked"
    p = svc.authenticate(new.key, "write")
    assert p.group_ids == frozenset(ids)
    info = svc.get_key(new.key_id)
    assert info and info.rotated_from == old.key_id and info.rate_limit_per_minute == 7
    assert svc.rotate_key(old.key_id) is None  # already revoked
    assert svc.rotate_key("0" * 16) is None


def test_rate_limit_is_per_key_and_recovers(svc: ApiKeyService, clock: Clock) -> None:
    a, _ = _key(svc, limit=2)
    b, _ = _key(svc, limit=2, groups=("other",))
    svc.authenticate(a.key, "read")
    svc.authenticate(a.key, "read")
    with pytest.raises(AuthError) as e:
        svc.authenticate(a.key, "read")
    assert e.value.code == "rate_limited" and e.value.retry_after
    svc.authenticate(b.key, "read")  # another key is unaffected
    clock.now += 61
    svc.authenticate(a.key, "read")


def test_failed_attempts_are_limited_per_client(
    svc: ApiKeyService, clock: Clock
) -> None:
    """Abuse: guessing keys from one source is cut off, even for a valid key."""
    good, _ = _key(svc)
    guess = "rgr_" + "a" * 16 + ".guess"
    for _i in range(4):
        with pytest.raises(AuthError) as e:
            svc.authenticate(guess, "read", client="1.2.3.4")
        assert e.value.code == "invalid_key"
    with pytest.raises(AuthError) as e:
        svc.authenticate(guess, "read", client="1.2.3.4")
    assert e.value.code == "rate_limited" and e.value.retry_after
    with pytest.raises(AuthError) as e:  # blocked client gets no verdict on a real key
        svc.authenticate(good.key, "read", client="1.2.3.4")
    assert e.value.code == "rate_limited"
    svc.authenticate(good.key, "read", client="5.6.7.8")  # other clients unaffected
    clock.now += 61
    svc.authenticate(good.key, "read", client="1.2.3.4")  # recovers after the window


def test_successful_and_scope_denied_calls_do_not_count_as_failures(
    svc: ApiKeyService,
) -> None:
    good, _ = _key(svc, limit=100)
    for _i in range(10):
        svc.authenticate(good.key, "read", client="c")
    for _i in range(5):
        with pytest.raises(AuthError) as e:
            svc.authenticate(good.key, "write", client="c")
        assert e.value.code == "insufficient_scope"


def test_rotation_grace_keeps_old_key_until_it_expires(
    svc: ApiKeyService, monkeypatch: pytest.MonkeyPatch
) -> None:
    old, _ = _key(svc, scopes=("read",))
    new = svc.rotate_key(old.key_id, grace_seconds=300)
    assert new is not None
    svc.authenticate(old.key, "read")  # both work during the grace window
    svc.authenticate(new.key, "read")
    assert svc.rotate_key(old.key_id) is None  # cannot be rotated twice
    real = keys_mod.utc_now
    monkeypatch.setattr(keys_mod, "utc_now", lambda: real() + timedelta(seconds=301))
    with pytest.raises(AuthError) as e:
        svc.authenticate(old.key, "read")
    assert e.value.code == "revoked"
    svc.authenticate(new.key, "read")


def test_revoke_ends_grace_immediately(svc: ApiKeyService) -> None:
    old, _ = _key(svc)
    svc.rotate_key(old.key_id, grace_seconds=300)
    assert svc.revoke_key(old.key_id) is True
    with pytest.raises(AuthError) as e:
        svc.authenticate(old.key, "read")
    assert e.value.code == "revoked"
    with pytest.raises(ValueError):
        svc.rotate_key(old.key_id, grace_seconds=-1)


def test_stored_hash_does_not_reveal_or_verify_key(
    svc: ApiKeyService, tmp_path: Path
) -> None:
    issued, _ = _key(svc)
    secret = issued.key.split(".")[1]
    dump = "\n".join(sqlite3.connect(tmp_path / "db.sqlite").iterdump())
    assert issued.key not in dump and secret not in dump
    row = (
        sqlite3.connect(tmp_path / "db.sqlite")
        .execute("SELECT key_hash FROM api_keys")
        .fetchone()
    )
    # Same DB under another pepper cannot authenticate the key (hash is keyed).
    other = ApiKeyService(tmp_path / "db.sqlite", "x" * 40)
    try:
        with pytest.raises(AuthError):
            other.authenticate(issued.key, "read")
    finally:
        other.close()
    assert row[0] != issued.key and len(row[0]) == 64


def test_short_pepper_refused(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        ApiKeyService(tmp_path / "x.sqlite", "short")


def test_key_never_reaches_logs(
    svc: ApiKeyService, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        issued, _ = _key(svc, limit=1)
        svc.authenticate(issued.key, "read")
        for call in (
            lambda: svc.authenticate(issued.key, "write"),
            lambda: svc.authenticate(issued.key, "read"),
            lambda: svc.authenticate(issued.key + "x", "read"),
        ):
            with pytest.raises(AuthError):
                call()
        rotated = svc.rotate_key(issued.key_id)
        svc.revoke_key(rotated.key_id)
    text = "\n".join(f"{r.name} {r.getMessage()}" for r in caplog.records)
    assert "auth_denied" in text  # the security log exists...
    secrets_ = [issued.key, rotated.key]
    for key in secrets_:
        for part in (key, key.split(".")[1], key.split(".")[1][:12]):
            assert part not in text  # ...and carries no key material


def test_migration_adds_auth_tables_to_pre_existing_database(tmp_path: Path) -> None:
    path = tmp_path / "old.sqlite"
    store = IngestStore(path)
    store.init_schema()
    store._conn.execute("PRAGMA user_version=0")  # database created before versioning
    store._conn.commit()
    store.close()
    svc = ApiKeyService(path, PEPPER)
    try:
        assert svc.create_group("g")
        store = IngestStore(path)
        store.init_schema()  # idempotent
        tables = {r[0] for r in store._conn.execute("SELECT name FROM sqlite_master")}
        store.close()
    finally:
        svc.close()
    assert {
        "documents",
        "ingest_jobs",
        "groups",
        "api_keys",
        "api_key_groups",
    } <= tables


def test_group_with_keys_cannot_be_deleted(svc: ApiKeyService) -> None:
    _, ids = _key(svc)
    with pytest.raises(sqlite3.IntegrityError):
        svc._conn.execute("DELETE FROM groups WHERE group_id = ?", (ids[0],))


def test_duplicate_group_name_rejected(svc: ApiKeyService) -> None:
    svc.create_group("g")
    with pytest.raises(sqlite3.IntegrityError):
        svc.create_group("g")


def test_set_key_groups_updates_binding_and_application_acl(svc: ApiKeyService) -> None:
    a, b = svc.create_group("a"), svc.create_group("b")
    issued = svc.create_key(app_name="app", group_ids=[a], scopes=["read"])
    info = svc.set_key_groups(issued.key_id, [a, b])
    assert set(info.group_ids) == {a, b}
    assert set(svc._application_groups("app") or ()) == {a, b}
    svc.revoke_key(issued.key_id)
    with pytest.raises(RuntimeError):
        svc.set_key_groups(issued.key_id, [a])


# --- HTTP / CLI ---


@pytest.fixture()
def http(svc: ApiKeyService):
    app = FastAPI()
    app.state.api_keys = svc

    @app.get("/r")
    def r(p: Principal = Depends(require_api_key("read"))) -> dict[str, str]:  # noqa: B008
        return {"id": p.id}

    @app.post("/w")
    def w(p: Principal = Depends(require_api_key("write"))) -> dict[str, str]:  # noqa: B008
        return {"id": p.id}

    return TestClient(app)


def test_http_statuses(http: TestClient, svc: ApiKeyService) -> None:
    issued, _ = _key(svc, limit=3)
    assert http.get("/r").status_code == 401
    assert http.get("/r", headers={"Authorization": "Bearer nope"}).status_code == 401
    ok = http.get("/r", headers={"Authorization": f"Bearer {issued.key}"})
    assert ok.status_code == 200 and ok.json() == {"id": issued.key_id}
    wrong = http.post("/w", headers={"Authorization": f"Bearer {issued.key}"})
    assert (
        wrong.status_code == 403
        and wrong.json()["detail"]["error"] == "insufficient_scope"
    )
    http.get("/r", headers={"Authorization": f"Bearer {issued.key}"})
    limited = http.get("/r", headers={"Authorization": f"Bearer {issued.key}"})
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) >= 1
    svc.revoke_key(issued.key_id)
    revoked = http.get("/r", headers={"Authorization": f"Bearer {issued.key}"})
    unknown = http.get("/r", headers={"Authorization": "Bearer nope"})

    def same(body):  # trace_id is per request, everything else must match
        return {**body, "detail": {**body["detail"], "trace_id": None}}

    assert revoked.status_code == 401 and same(revoked.json()) == same(
        unknown.json()
    )  # indistinguishable
    assert issued.key not in revoked.text


# --- HTTP / CLI ---


def test_cli_group_key_lifecycle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("RAGGER_API_KEY_PEPPER", PEPPER)
    assert cli_main(["group", "create", "support"]) == 0
    assert cli_main(["group", "list"]) == 0
    assert cli_main(["group", "create", "support"]) == 1  # duplicate
    capsys.readouterr()
    assert cli_main(["key", "create", "--app", "bot", "--group", "ghost"]) == 2
    assert cli_main(["key", "create", "--app", "bot", "--group", "support"]) == 0
    out = capsys.readouterr().out
    key = next(
        line.split(": ", 1)[1] for line in out.splitlines() if line.startswith("key: ")
    )
    assert cli_main(["key", "list"]) == 0
    listing = capsys.readouterr().out
    assert "bot" in listing and key not in listing and key.split(".")[1] not in listing
    key_id = next(
        line.split(": ", 1)[1] for line in out.splitlines() if line.startswith("key_id")
    )
    assert cli_main(["key", "rotate", key_id, "--grace", "0"]) == 0
    assert cli_main(["key", "revoke", key_id]) == 1  # already revoked by rotation
    svc = ApiKeyService(tmp_path / "sqlite" / "ragger.db", PEPPER)
    try:
        with pytest.raises(AuthError):
            svc.authenticate(key, "read")
    finally:
        svc.close()


def test_cli_refuses_without_pepper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("RAGGER_API_KEY_PEPPER", raising=False)
    assert cli_main(["group", "list"]) == 2
    assert "PEPPER" in capsys.readouterr().err


def test_http_brute_force_gets_429(http: TestClient) -> None:
    codes = [
        http.get("/r", headers={"Authorization": f"Bearer bad{i}"}).status_code
        for i in range(6)
    ]
    assert codes == [401, 401, 401, 401, 429, 429]
