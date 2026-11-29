"""API keys per application (AUTH-06, D-12): issue, verify, rotate, revoke.

Key format `rgr_<key_id>.<secret>`: `key_id` is a public 16-hex handle, `secret` is
256 random bits. Only HMAC-SHA256(pepper, full key) is stored; the key is high
entropy, so a fast keyed hash is enough and a DB leak alone cannot verify guesses.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, NoReturn
from uuid import uuid4

from ragger.db.migrations import migrate
from ragger.db.store import _iso, utc_now

log = logging.getLogger("ragger.auth")

Scope = Literal["read", "write"]
SCOPES: tuple[str, ...] = ("read", "write")
KEY_PREFIX = "rgr_"
MIN_PEPPER_LEN = 32
DEFAULT_RATE_LIMIT = 60


class AuthError(Exception):
    """`code` is one of invalid_key, revoked, insufficient_scope, rate_limited."""

    def __init__(self, code: str, retry_after: int | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.retry_after = retry_after


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Principal:
    """Contract ACL principal (docs/r0-contracts.md). API keys own no documents."""

    kind: Literal["user", "api_key", "local"]
    id: str
    owner_id: str | None
    group_ids: frozenset[str]
    scopes: frozenset[str] = frozenset()

    def can_access(self, owner_id: str, group_ids: list[str]) -> bool:
        if self.owner_id is not None and owner_id == self.owner_id:
            return True
        return bool(self.group_ids & set(group_ids))


@dataclass(frozen=True)
class IssuedKey:
    key_id: str
    key: str  # shown once; never stored


@dataclass(frozen=True)
class KeyInfo:
    key_id: str
    app_name: str
    scopes: tuple[str, ...]
    group_ids: tuple[str, ...]
    rate_limit_per_minute: int
    created_at: str
    revoked_at: str | None
    rotated_from: str | None


class RateLimiter:
    """Per-key sliding one-minute window, in process (limits reset on restart)."""

    def __init__(self, clock: Callable[[], float] | None = None) -> None:
        self._clock = clock or time.monotonic
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def check(self, key_id: str, limit: int) -> None:
        now = self._clock()
        with self._lock:
            hits = [t for t in self._hits.get(key_id, []) if now - t < 60.0]
            if len(hits) >= limit:
                self._hits[key_id] = hits
                raise AuthError(
                    "rate_limited", retry_after=max(1, int(60 - (now - hits[0])) + 1)
                )
            hits.append(now)
            self._hits[key_id] = hits


def hash_key(key: str, pepper: str) -> str:
    return hmac.new(pepper.encode(), key.encode(), hashlib.sha256).hexdigest()


def _split(key: str) -> str | None:
    """Return key_id when `key` is well formed, else None."""
    if not key.startswith(KEY_PREFIX) or key.count(".") != 1:
        return None
    key_id, secret = key[len(KEY_PREFIX) :].split(".")
    if (
        len(key_id) != 16
        or not secret
        or any(c not in "0123456789abcdef" for c in key_id)
    ):
        return None
    return key_id


class ApiKeyService:
    def __init__(
        self,
        path: Path,
        pepper: str,
        limiter: RateLimiter | None = None,
    ) -> None:
        if len(pepper) < MIN_PEPPER_LEN:
            raise ConfigError(
                f"RAGGER_API_KEY_PEPPER must be at least {MIN_PEPPER_LEN} characters"
            )
        self._pepper = pepper
        self._limiter = limiter or RateLimiter()
        self._conn = sqlite3.connect(path, check_same_thread=False, timeout=5.0)
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        migrate(self._conn)

    def close(self) -> None:
        self._conn.close()

    # --- groups ---------------------------------------------------------------

    def create_group(self, name: str) -> str:
        group_id = str(uuid4())
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO groups (group_id, name, created_at) VALUES (?, ?, ?)",
                (group_id, name, _iso(utc_now())),
            )
        return group_id

    def list_groups(self) -> list[tuple[str, str]]:
        rows = self._conn.execute(
            "SELECT group_id, name FROM groups ORDER BY name"
        ).fetchall()
        return [(r["group_id"], r["name"]) for r in rows]

    def group_id_by_name(self, name: str) -> str | None:
        row = self._conn.execute(
            "SELECT group_id FROM groups WHERE name = ?", (name,)
        ).fetchone()
        return None if row is None else str(row["group_id"])

    # --- keys -----------------------------------------------------------------

    def create_key(
        self,
        *,
        app_name: str,
        group_ids: list[str],
        scopes: list[str],
        rate_limit_per_minute: int = DEFAULT_RATE_LIMIT,
        rotated_from: str | None = None,
    ) -> IssuedKey:
        bad = [s for s in scopes if s not in SCOPES]
        if bad or not scopes:
            raise ValueError("scopes must be a non-empty subset of read, write")
        key_id = secrets.token_hex(8)
        key = f"{KEY_PREFIX}{key_id}.{secrets.token_urlsafe(32)}"
        with self._lock, self._conn:
            self._insert_key(
                key_id,
                hash_key(key, self._pepper),
                app_name,
                group_ids,
                scopes,
                rate_limit_per_minute,
                rotated_from,
            )
        log.info("api_key_created key_id=%s app=%s", key_id, app_name)
        return IssuedKey(key_id=key_id, key=key)

    def _insert_key(
        self,
        key_id: str,
        key_hash: str,
        app_name: str,
        group_ids: list[str],
        scopes: list[str],
        rate_limit: int,
        rotated_from: str | None,
    ) -> None:
        self._conn.execute(
            "INSERT INTO api_keys (key_id, app_name, key_hash, scopes, "
            "rate_limit_per_minute, created_at, rotated_from) "
            "VALUES (?,?,?,?,?,?,?)",
            (
                key_id,
                app_name,
                key_hash,
                json.dumps(sorted(set(scopes))),
                rate_limit,
                _iso(utc_now()),
                rotated_from,
            ),
        )
        self._conn.executemany(
            "INSERT INTO api_key_groups (key_id, group_id) VALUES (?, ?)",
            [(key_id, g) for g in sorted(set(group_ids))],
        )

    def get_key(self, key_id: str) -> KeyInfo | None:
        row = self._conn.execute(
            "SELECT * FROM api_keys WHERE key_id = ?", (key_id,)
        ).fetchone()
        return None if row is None else self._info(row)

    def list_keys(self) -> list[KeyInfo]:
        rows = self._conn.execute(
            "SELECT * FROM api_keys ORDER BY created_at, key_id"
        ).fetchall()
        return [self._info(r) for r in rows]

    def _info(self, row: sqlite3.Row) -> KeyInfo:
        groups = self._conn.execute(
            "SELECT group_id FROM api_key_groups WHERE key_id = ? ORDER BY group_id",
            (row["key_id"],),
        ).fetchall()
        return KeyInfo(
            key_id=row["key_id"],
            app_name=row["app_name"],
            scopes=tuple(json.loads(row["scopes"])),
            group_ids=tuple(g["group_id"] for g in groups),
            rate_limit_per_minute=int(row["rate_limit_per_minute"]),
            created_at=row["created_at"],
            revoked_at=row["revoked_at"],
            rotated_from=row["rotated_from"],
        )

    def revoke_key(self, key_id: str) -> bool:
        """True when a live key was revoked now; False if unknown or already revoked."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE api_keys SET revoked_at = ? "
                "WHERE key_id = ? AND revoked_at IS NULL",
                (_iso(utc_now()), key_id),
            )
        if cur.rowcount:
            log.info("api_key_revoked key_id=%s", key_id)
        return bool(cur.rowcount)

    def rotate_key(self, key_id: str) -> IssuedKey | None:
        """Issue a replacement (same app/groups/scopes/limit), revoking the old key in
        one transaction. None when the key is unknown or already revoked."""
        new_id = secrets.token_hex(8)
        new_key = f"{KEY_PREFIX}{new_id}.{secrets.token_urlsafe(32)}"
        with self._lock, self._conn:
            old = self._conn.execute(
                "SELECT * FROM api_keys WHERE key_id = ? AND revoked_at IS NULL",
                (key_id,),
            ).fetchone()
            if old is None:
                return None
            info = self._info(old)
            self._conn.execute(
                "UPDATE api_keys SET revoked_at = ? WHERE key_id = ?",
                (_iso(utc_now()), key_id),
            )
            self._insert_key(
                new_id,
                hash_key(new_key, self._pepper),
                info.app_name,
                list(info.group_ids),
                list(info.scopes),
                info.rate_limit_per_minute,
                key_id,
            )
        log.info("api_key_rotated key_id=%s new_key_id=%s", key_id, new_id)
        return IssuedKey(key_id=new_id, key=new_key)

    # --- verification -----------------------------------------------------------

    def authenticate(self, key: str, scope: Scope) -> Principal:
        """Raise AuthError unless `key` is live, has `scope` and is within its limit."""
        key_id = _split(key)
        row = None
        if key_id is not None:
            row = self._conn.execute(
                "SELECT * FROM api_keys WHERE key_id = ?", (key_id,)
            ).fetchone()
        # Hash even for unknown ids so timing does not reveal which ids exist.
        digest = hash_key(key, self._pepper)
        if row is None or not hmac.compare_digest(digest, row["key_hash"]):
            self._deny("invalid_key", None)
        assert row is not None and key_id is not None
        if row["revoked_at"] is not None:
            self._deny("revoked", key_id)
        try:
            self._limiter.check(key_id, int(row["rate_limit_per_minute"]))
        except AuthError as exc:
            self._deny(exc.code, key_id, exc.retry_after)
        info = self._info(row)
        if scope not in info.scopes:
            self._deny("insufficient_scope", key_id)
        return Principal(
            kind="api_key",
            id=key_id,
            owner_id=None,
            group_ids=frozenset(info.group_ids),
            scopes=frozenset(info.scopes),
        )

    @staticmethod
    def _deny(
        code: str, key_id: str | None, retry_after: int | None = None
    ) -> NoReturn:
        log.warning("auth_denied reason=%s key_id=%s", code, key_id or "-")
        raise AuthError(code, retry_after)
