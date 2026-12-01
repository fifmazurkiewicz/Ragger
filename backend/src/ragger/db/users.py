"""UI users and server-side sessions (AUTH-02). Passwords: argon2id; tokens: SHA-256."""

from __future__ import annotations

import hashlib
import re
import secrets
import sqlite3
import threading
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from ragger.db.migrations import migrate
from ragger.db.store import _iso, utc_now

ROLES: tuple[str, ...] = ("admin", "user")
MIN_PASSWORD_LEN = 12
MAX_PASSWORD_LEN = 256
SESSION_TTL_SECONDS = 7 * 24 * 3600
_LOGIN_RE = re.compile(r"^[A-Za-z0-9._@+-]{1,64}$")

_hasher = PasswordHasher()
_dummy_hash: str | None = None


class LoginTaken(Exception):
    pass


class UnknownGroup(Exception):
    pass


class UnknownUser(Exception):
    pass


@dataclass(frozen=True)
class User:
    id: str
    login: str
    role: str


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _burn_verify(password: str) -> None:
    """Spend the same time as a real check so unknown logins are not distinguishable."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = _hasher.hash(secrets.token_urlsafe(16))
    try:
        _hasher.verify(_dummy_hash, password)
    except VerificationError:
        pass


def check_password_policy(password: str) -> None:
    if not MIN_PASSWORD_LEN <= len(password) <= MAX_PASSWORD_LEN:
        raise ValueError(
            f"password must be {MIN_PASSWORD_LEN}-{MAX_PASSWORD_LEN} characters"
        )


class UserStore:
    def __init__(self, path: Path) -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False, timeout=5.0)
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        migrate(self._conn)

    def close(self) -> None:
        self._conn.close()

    def count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])

    def create_user(self, login: str, password: str, role: str) -> User:
        login = login.strip()
        if not _LOGIN_RE.fullmatch(login):
            raise ValueError("invalid login")
        if role not in ROLES:
            raise ValueError("invalid role")
        check_password_policy(password)
        user_id = str(uuid4())
        now = _iso(utc_now())
        digest = _hasher.hash(password)
        try:
            with self._lock, self._conn:
                self._conn.execute(
                    "INSERT INTO users (id, login, password_hash, role, created_at, "
                    "updated_at) VALUES (?,?,?,?,?,?)",
                    (user_id, login, digest, role, now, now),
                )
        except sqlite3.IntegrityError:
            raise LoginTaken(login) from None
        return User(user_id, login, role)

    def authenticate(self, login: str, password: str) -> User | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT id, login, role, password_hash FROM users WHERE login = ?",
                (login.strip(),),
            ).fetchone()
        if row is None:
            _burn_verify(password)
            return None
        try:
            _hasher.verify(row["password_hash"], password)
        except (VerificationError, InvalidHashError):
            return None
        if _hasher.check_needs_rehash(row["password_hash"]):
            self._store_hash(row["id"], password)
        return User(row["id"], row["login"], row["role"])

    def _store_hash(self, user_id: str, password: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                (_hasher.hash(password), _iso(utc_now()), user_id),
            )

    def set_password(self, login: str, new_password: str) -> bool:
        """Admin/CLI reset: no current password needed; revokes every session."""
        return self._reset_password(
            "SELECT id FROM users WHERE login = ?", login.strip(), new_password
        )

    def set_password_by_id(self, user_id: str, new_password: str) -> bool:
        """Same as `set_password`, addressed by user id (admin API)."""
        return self._reset_password(
            "SELECT id FROM users WHERE id = ?", user_id, new_password
        )

    def _reset_password(self, select_sql: str, value: str, new_password: str) -> bool:
        check_password_policy(new_password)
        with self._lock:
            row = self._conn.execute(select_sql, (value,)).fetchone()
        if row is None:
            return False
        self._store_hash(row["id"], new_password)
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM user_sessions WHERE user_id = ?", (row["id"],)
            )
        return True

    def change_password(
        self, user_id: str, current: str, new: str, *, keep_token: str | None
    ) -> bool:
        """False when `current` is wrong. Other sessions of the user are revoked."""
        check_password_policy(new)
        with self._lock:
            row = self._conn.execute(
                "SELECT password_hash FROM users WHERE id = ?", (user_id,)
            ).fetchone()
        if row is None:
            return False
        try:
            _hasher.verify(row["password_hash"], current)
        except (VerificationError, InvalidHashError):
            return False
        self._store_hash(user_id, new)
        keep = _token_hash(keep_token) if keep_token else ""
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM user_sessions WHERE user_id = ? AND token_hash != ?",
                (user_id, keep),
            )
        return True

    def create_session(
        self, user_id: str, ttl_seconds: int = SESSION_TTL_SECONDS
    ) -> str:
        token = secrets.token_urlsafe(32)
        now = utc_now()
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM user_sessions WHERE expires_at <= ?", (_iso(now),)
            )
            self._conn.execute(
                "INSERT INTO user_sessions (token_hash, user_id, created_at, "
                "expires_at) VALUES (?,?,?,?)",
                (
                    _token_hash(token),
                    user_id,
                    _iso(now),
                    _iso(now + timedelta(seconds=ttl_seconds)),
                ),
            )
        return token

    def user_for_session(self, token: str) -> User | None:
        if not token:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT u.id, u.login, u.role FROM user_sessions s "
                "JOIN users u ON u.id = s.user_id "
                "WHERE s.token_hash = ? AND s.expires_at > ?",
                (_token_hash(token), _iso(utc_now())),
            ).fetchone()
        return None if row is None else User(row["id"], row["login"], row["role"])

    def delete_session(self, token: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM user_sessions WHERE token_hash = ?", (_token_hash(token),)
            )

    def list_users(self) -> list[User]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, login, role FROM users ORDER BY login"
            ).fetchall()
        return [User(r["id"], r["login"], r["role"]) for r in rows]

    def _group_exists(self, group_id: str) -> bool:
        return (
            self._conn.execute(
                "SELECT 1 FROM groups WHERE group_id = ?", (group_id,)
            ).fetchone()
            is not None
        )

    def add_member(self, group_id: str, user_id: str) -> None:
        """Idempotent. Raises `UnknownGroup` / `UnknownUser`."""
        with self._lock, self._conn:
            if not self._group_exists(group_id):
                raise UnknownGroup(group_id)
            if not self._conn.execute(
                "SELECT 1 FROM users WHERE id = ?", (user_id,)
            ).fetchone():
                raise UnknownUser(user_id)
            self._conn.execute(
                "INSERT OR IGNORE INTO memberships (user_id, group_id, created_at) "
                "VALUES (?,?,?)",
                (user_id, group_id, _iso(utc_now())),
            )

    def remove_member(self, group_id: str, user_id: str) -> None:
        """Idempotent for a user that is not a member. Raises `UnknownGroup`."""
        with self._lock, self._conn:
            if not self._group_exists(group_id):
                raise UnknownGroup(group_id)
            self._conn.execute(
                "DELETE FROM memberships WHERE group_id = ? AND user_id = ?",
                (group_id, user_id),
            )

    def list_members(self, group_id: str) -> list[User]:
        """Raises `UnknownGroup`."""
        with self._lock:
            if not self._group_exists(group_id):
                raise UnknownGroup(group_id)
            rows = self._conn.execute(
                "SELECT u.id, u.login, u.role FROM memberships m "
                "JOIN users u ON u.id = m.user_id WHERE m.group_id = ? "
                "ORDER BY u.login",
                (group_id,),
            ).fetchall()
        return [User(r["id"], r["login"], r["role"]) for r in rows]

    def user_group_ids(self, user_id: str) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT group_id FROM memberships WHERE user_id = ? ORDER BY group_id",
                (user_id,),
            ).fetchall()
        return [r["group_id"] for r in rows]
