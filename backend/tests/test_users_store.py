"""AUTH-02: user store (argon2), sessions, first-admin bootstrap."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from ragger.auth.bootstrap import ensure_admin_user
from ragger.db.users import LoginTaken, UserStore

PASSWORD = "correct horse battery"


@pytest.fixture()
def store(tmp_path: Path):
    s = UserStore(tmp_path / "users.sqlite")
    yield s
    s.close()


def test_create_user_stores_argon2_hash_not_plaintext(
    store: UserStore, tmp_path: Path
) -> None:
    user = store.create_user("Alice", PASSWORD, "user")
    assert user.login == "Alice" and user.role == "user"
    raw = sqlite3.connect(tmp_path / "users.sqlite")
    (stored,) = raw.execute("SELECT password_hash FROM users").fetchone()
    raw.close()
    assert stored.startswith("$argon2id$") and PASSWORD not in stored


def test_login_is_unique_case_insensitive(store: UserStore) -> None:
    store.create_user("alice", PASSWORD, "user")
    with pytest.raises(LoginTaken):
        store.create_user("ALICE", PASSWORD, "admin")


@pytest.mark.parametrize("login", ["", "  ", "a b", "x" * 65, "a/b"])
def test_invalid_login_rejected(store: UserStore, login: str) -> None:
    with pytest.raises(ValueError):
        store.create_user(login, PASSWORD, "user")


def test_short_password_and_bad_role_rejected(store: UserStore) -> None:
    with pytest.raises(ValueError):
        store.create_user("bob", "short-pass", "user")
    with pytest.raises(ValueError):
        store.create_user("bob", PASSWORD, "root")


def test_authenticate(store: UserStore) -> None:
    store.create_user("alice", PASSWORD, "admin")
    assert store.authenticate("ALICE", PASSWORD) is not None
    assert store.authenticate("alice", "wrong") is None
    assert store.authenticate("nobody", PASSWORD) is None


def test_session_roundtrip_stores_only_token_hash(
    store: UserStore, tmp_path: Path
) -> None:
    user = store.create_user("alice", PASSWORD, "user")
    token = store.create_session(user.id)
    found = store.user_for_session(token)
    assert found is not None and found.id == user.id
    assert store.user_for_session("garbage") is None
    raw = sqlite3.connect(tmp_path / "users.sqlite")
    (stored,) = raw.execute("SELECT token_hash FROM user_sessions").fetchone()
    raw.close()
    assert stored != token and token not in stored
    store.delete_session(token)
    assert store.user_for_session(token) is None


def test_expired_session_is_rejected(store: UserStore) -> None:
    user = store.create_user("alice", PASSWORD, "user")
    token = store.create_session(user.id, ttl_seconds=-1)
    assert store.user_for_session(token) is None


def test_change_password_keeps_current_session_drops_others(store: UserStore) -> None:
    user = store.create_user("alice", PASSWORD, "user")
    keep = store.create_session(user.id)
    other = store.create_session(user.id)
    new = "an entirely new passphrase"
    assert store.change_password(user.id, "wrong", new, keep_token=keep) is False
    assert store.change_password(user.id, PASSWORD, new, keep_token=keep) is True
    assert store.authenticate("alice", PASSWORD) is None
    assert store.authenticate("alice", new) is not None
    assert store.user_for_session(keep) is not None
    assert store.user_for_session(other) is None


def test_change_password_enforces_min_length(store: UserStore) -> None:
    user = store.create_user("alice", PASSWORD, "user")
    with pytest.raises(ValueError):
        store.change_password(user.id, PASSWORD, "short", keep_token=None)


def test_bootstrap_creates_first_admin_once(store: UserStore) -> None:
    assert ensure_admin_user(store, "root", PASSWORD) == "created"
    assert ensure_admin_user(store, "other", PASSWORD) == "exists"
    assert store.count() == 1
    user = store.authenticate("root", PASSWORD)
    assert user is not None and user.role == "admin"


def test_cli_user_create_and_set_password(
    store: UserStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io

    from ragger.cli import _parser, run_user

    def call(*argv: str, stdin: str = "") -> int:
        monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
        return run_user(_parser().parse_args(["user", *argv]), store)

    assert (
        call("create", "boss", "--role", "admin", "--password-stdin", stdin=PASSWORD)
        == 0
    )
    assert call("create", "boss", "--password-stdin", stdin=PASSWORD) == 1
    assert call("create", "weak", "--password-stdin", stdin="short") == 2
    new = "a brand new passphrase"
    assert call("set-password", "boss", "--password-stdin", stdin=new) == 0
    assert call("set-password", "ghost", "--password-stdin", stdin=new) == 1
    user = store.authenticate("boss", new)
    assert user is not None and user.role == "admin"
    assert call("list") == 0


def test_bootstrap_skips_or_rejects_weak_config(store: UserStore) -> None:
    assert ensure_admin_user(store, "", PASSWORD) == "skipped"
    assert ensure_admin_user(store, "root", "") == "skipped"
    assert ensure_admin_user(store, "root", "short") == "invalid"
    assert store.count() == 0
