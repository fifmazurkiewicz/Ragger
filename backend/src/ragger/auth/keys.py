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
import re
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Literal, NoReturn
from uuid import uuid4

from ragger.db.migrations import migrate
from ragger.db.store import _iso, utc_now

log = logging.getLogger("ragger.auth")

Scope = Literal["read", "write", "groups", "logs", "analyze_reindex"]
SCOPES: tuple[str, ...] = ("read", "write", "groups", "logs", "analyze_reindex")
MAX_GROUPS_PER_KEY = 100
LOGS_RATE_PER_MINUTE = 300
KEY_PREFIX = "rgr_"
MIN_PEPPER_LEN = 32
DEFAULT_RATE_LIMIT = 60
DEFAULT_MAX_FAILURES = 10  # failed authentications per client per minute
DEFAULT_ROTATION_GRACE_SECONDS = 300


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

    kind: Literal["user", "api_key", "local", "admin"]
    id: str
    owner_id: str | None
    group_ids: frozenset[str]
    scopes: frozenset[str] = frozenset()
    app_name: str | None = None

    def can_access(self, owner_id: str, group_ids: list[str]) -> bool:
        if self.kind == "admin":
            return True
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
    expires_at: str | None = None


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


class FailureLimiter:
    """Brute-force guard: failed authentications per client in a sliding minute.

    In process, like RateLimiter: one worker in R3 (limits reset on restart and
    multiply across workers). Once a client is over the limit it is refused
    before any key is looked up, so guessing gets no further signal."""

    def __init__(
        self,
        max_failures: int = DEFAULT_MAX_FAILURES,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._max = max_failures
        self._clock = clock or time.monotonic
        self._fails: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def check(self, client: str) -> None:
        now = self._clock()
        with self._lock:
            fails = [t for t in self._fails.get(client, []) if now - t < 60.0]
            if fails:
                self._fails[client] = fails
            else:
                self._fails.pop(client, None)
            if len(fails) >= self._max:
                raise AuthError(
                    "rate_limited", retry_after=max(1, int(60 - (now - fails[0])) + 1)
                )

    def record(self, client: str) -> None:
        with self._lock:
            self._fails.setdefault(client, []).append(self._clock())


def hash_key(key: str, pepper: str) -> str:
    return hmac.new(pepper.encode(), key.encode(), hashlib.sha256).hexdigest()


def parse_key_id(key: str) -> str | None:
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


def _today() -> str:
    return utc_now().strftime("%Y-%m-%d")


def _seconds_to_utc_midnight() -> int:
    now = utc_now()
    tomorrow = (now + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return max(1, int((tomorrow - now).total_seconds()) + 1)


def _split(key: str) -> str | None:
    return parse_key_id(key)


class ApiKeyService:
    def __init__(
        self,
        path: Path,
        pepper: str,
        limiter: RateLimiter | None = None,
        failures: FailureLimiter | None = None,
        daily_cost_budget_usd: float = 0.0,
    ) -> None:
        if len(pepper) < MIN_PEPPER_LEN:
            raise ConfigError(
                f"RAGGER_API_KEY_PEPPER must be at least {MIN_PEPPER_LEN} characters"
            )
        self._pepper = pepper
        self._limiter = limiter or RateLimiter()
        self._failures = failures or FailureLimiter()
        self._daily_budget = max(0.0, daily_cost_budget_usd)
        self._conn = sqlite3.connect(path, check_same_thread=False, timeout=5.0)
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        migrate(self._conn)

    def close(self) -> None:
        self._conn.close()

    # --- groups ---------------------------------------------------------------

    def create_group(
        self,
        name: str,
        *,
        slug: str | None = None,
        actor: str = "admin",
        key_id: str | None = None,
    ) -> str:
        if slug is not None and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            raise ValueError("invalid group slug")
        group_id = slug if slug is not None else str(uuid4())
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO groups (group_id, name, created_at) VALUES (?, ?, ?)",
                (group_id, name, _iso(utc_now())),
            )
            self._group_audit("group_created", group_id, name, actor, key_id)
        return group_id

    def create_group_for_key(self, key_id: str, name: str, *, slug: str) -> str:
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT app_name FROM api_keys WHERE key_id = ?", (key_id,)
            ).fetchone()
            if row is None:
                raise LookupError("unknown key")
            count = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM api_key_groups WHERE key_id = ?", (key_id,)
                ).fetchone()[0]
            )
            if count >= MAX_GROUPS_PER_KEY:
                raise OverflowError("group limit exceeded")
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
                raise ValueError("invalid group slug")
            now = _iso(utc_now())
            self._conn.execute(
                "INSERT INTO groups (group_id, name, created_at) VALUES (?, ?, ?)",
                (slug, name, now),
            )
            app_name = str(row["app_name"])
            self._conn.execute(
                "INSERT INTO application_groups (app_name, group_id) VALUES (?, ?)",
                (app_name, slug),
            )
            self._conn.execute(
                "INSERT INTO api_key_groups (key_id, group_id) VALUES (?, ?)",
                (key_id, slug),
            )
            self._group_audit("group_created", slug, name, key_id, key_id)
        return slug

    def list_group_rows_for_key(self, key_id: str) -> list[tuple[str, str, str]]:
        rows = self._conn.execute(
            "SELECT g.group_id, g.name, g.created_at FROM groups g "
            "JOIN api_key_groups kg ON kg.group_id = g.group_id "
            "WHERE kg.key_id = ? ORDER BY g.name, g.group_id",
            (key_id,),
        ).fetchall()
        return [(str(r[0]), str(r[1]), str(r[2])) for r in rows]

    def key_has_group(self, key_id: str, group_id: str) -> bool:
        return (
            self._conn.execute(
                "SELECT 1 FROM api_key_groups WHERE key_id = ? AND group_id = ?",
                (key_id, group_id),
            ).fetchone()
            is not None
        )

    def delete_group(
        self, group_id: str, *, actor: str, key_id: str | None = None
    ) -> bool:
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT name FROM groups WHERE group_id = ?", (group_id,)
            ).fetchone()
            if row is None:
                return False
            name = str(row["name"])
            self._conn.execute(
                "DELETE FROM api_key_groups WHERE group_id = ?", (group_id,)
            )
            self._conn.execute(
                "DELETE FROM application_groups WHERE group_id = ?", (group_id,)
            )
            self._conn.execute("DELETE FROM groups WHERE group_id = ?", (group_id,))
            self._group_audit("group_deleted", group_id, name, actor, key_id)
        return True

    def _group_audit(
        self,
        event: str,
        group_id: str,
        name: str,
        actor: str,
        key_id: str | None,
    ) -> None:
        self._conn.execute(
            "INSERT INTO group_audit (at, event, group_id, name, actor, key_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (_iso(utc_now()), event, group_id, name, actor, key_id),
        )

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

    def get_group_row(self, group_id: str) -> tuple[str, str, str] | None:
        row = self._conn.execute(
            "SELECT group_id, name, created_at FROM groups WHERE group_id = ?",
            (group_id,),
        ).fetchone()
        if row is None:
            return None
        return (str(row["group_id"]), str(row["name"]), str(row["created_at"]))

    def list_group_rows(self) -> list[tuple[str, str, str]]:
        rows = self._conn.execute(
            "SELECT group_id, name, created_at FROM groups ORDER BY name"
        ).fetchall()
        out: list[tuple[str, str, str]] = []
        for r in rows:
            out.append((str(r["group_id"]), str(r["name"]), str(r["created_at"])))
        return out

    def unknown_group_ids(self, group_ids: list[str]) -> list[str]:
        if not group_ids:
            return []
        placeholders = ",".join("?" for _ in group_ids)
        found = {
            str(r[0])
            for r in self._conn.execute(
                f"SELECT group_id FROM groups WHERE group_id IN ({placeholders})",
                group_ids,
            )
        }
        return sorted(set(group_ids) - found)

    def _key_active_for_admin(self, row: sqlite3.Row) -> bool:
        revoked = row["revoked_at"]
        if revoked is None:
            return True
        return bool(revoked > _iso(utc_now()))

    # --- applications ---------------------------------------------------------

    def _application_groups(self, app_name: str) -> tuple[str, ...] | None:
        if (
            self._conn.execute(
                "SELECT 1 FROM applications WHERE app_name=?", (app_name,)
            ).fetchone()
            is None
        ):
            return None
        return tuple(
            r[0]
            for r in self._conn.execute(
                "SELECT group_id FROM application_groups "
                "WHERE app_name=? ORDER BY group_id",
                (app_name,),
            )
        )

    def create_application(self, app_name: str, group_ids: list[str]) -> None:
        if not group_ids:
            raise ValueError("application requires at least one group")
        with self._lock, self._conn:
            self._conn.execute("INSERT INTO applications VALUES (?)", (app_name,))
            self._conn.executemany(
                "INSERT INTO application_groups VALUES (?,?)",
                [(app_name, g) for g in sorted(set(group_ids))],
            )

    def set_application_groups(self, app_name: str, group_ids: list[str]) -> None:
        if not group_ids:
            raise ValueError("application requires at least one group")
        with self._lock, self._conn:
            if self._application_groups(app_name) is None:
                raise ValueError("unknown application")
            self._conn.execute(
                "DELETE FROM application_groups WHERE app_name=?", (app_name,)
            )
            self._conn.executemany(
                "INSERT INTO application_groups VALUES (?,?)",
                [(app_name, g) for g in sorted(set(group_ids))],
            )

    def list_applications(self) -> list[tuple[str, tuple[str, ...]]]:
        return [
            (r[0], self._application_groups(r[0]) or ())
            for r in self._conn.execute(
                "SELECT app_name FROM applications ORDER BY app_name"
            )
        ]

    def list_applications_admin(self) -> list[tuple[str, int, tuple[str, ...]]]:
        """Derived view: per app, active key count and union of key groups."""
        now = _iso(utc_now())
        apps = [
            str(r[0])
            for r in self._conn.execute(
                "SELECT DISTINCT app_name FROM api_keys "
                "WHERE (revoked_at IS NULL OR revoked_at > ?) "
                "AND (expires_at IS NULL OR expires_at > ?) "
                "ORDER BY app_name",
                (now, now),
            )
        ]
        result: list[tuple[str, int, tuple[str, ...]]] = []
        for app_name in apps:
            count = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM api_keys WHERE app_name = ? "
                    "AND (revoked_at IS NULL OR revoked_at > ?) "
                    "AND (expires_at IS NULL OR expires_at > ?)",
                    (app_name, now, now),
                ).fetchone()[0]
            )
            group_ids = tuple(
                str(r[0])
                for r in self._conn.execute(
                    "SELECT DISTINCT g.group_id FROM api_key_groups g "
                    "JOIN api_keys k ON k.key_id = g.key_id "
                    "WHERE k.app_name = ? "
                    "AND (k.revoked_at IS NULL OR k.revoked_at > ?) "
                    "AND (k.expires_at IS NULL OR k.expires_at > ?) "
                    "ORDER BY g.group_id",
                    (app_name, now, now),
                )
            )
            result.append((app_name, count, group_ids))
        return result

    # --- keys -----------------------------------------------------------------

    def create_key(
        self,
        *,
        app_name: str,
        group_ids: list[str],
        scopes: list[str],
        rate_limit_per_minute: int = DEFAULT_RATE_LIMIT,
        rotated_from: str | None = None,
        expires_at: str | None = None,
        actor: str = "system",
    ) -> IssuedKey:
        if expires_at is not None and expires_at <= _iso(utc_now()):
            raise ValueError("expires_at must be in the future")
        bad = [s for s in scopes if s not in SCOPES]
        if bad or not scopes:
            raise ValueError(
                f"scopes must be a non-empty subset of {', '.join(SCOPES)}"
            )
        key_id = secrets.token_hex(8)
        key = f"{KEY_PREFIX}{key_id}.{secrets.token_urlsafe(32)}"
        if not group_ids:
            raise ValueError("key requires at least one group")
        with self._lock, self._conn:
            allowed = self._application_groups(app_name)
            if allowed is None:
                self._conn.execute("INSERT INTO applications VALUES (?)", (app_name,))
                self._conn.executemany(
                    "INSERT INTO application_groups VALUES (?,?)",
                    [(app_name, g) for g in sorted(set(group_ids))],
                )
            elif not set(group_ids) <= set(allowed):
                raise ValueError("key groups must belong to application")
            self._insert_key(
                key_id,
                hash_key(key, self._pepper),
                app_name,
                group_ids,
                scopes,
                rate_limit_per_minute,
                rotated_from,
                expires_at,
            )
            self._audit(
                "key_created",
                key_id,
                app_name,
                actor,
                {
                    "scopes": sorted(set(scopes)),
                    "group_ids": sorted(set(group_ids)),
                    "expires_at": expires_at,
                },
            )
        log.info("api_key_created key_id=%s app=%s", key_id, app_name)
        return IssuedKey(key_id=key_id, key=key)

    def ensure_plaintext_key(
        self,
        key: str,
        *,
        app_name: str,
        group_ids: list[str],
        scopes: list[str],
        rate_limit_per_minute: int = DEFAULT_RATE_LIMIT,
    ) -> Literal["created", "exists", "reactivated"]:
        """Upsert a known plaintext key by hash; never mints a different secret.

        Idempotent for the same key + pepper: second call returns ``exists``.
        Does not rotate other keys on the application.
        """
        bad = [s for s in scopes if s not in SCOPES]
        if bad or not scopes:
            raise ValueError(
                f"scopes must be a non-empty subset of {', '.join(SCOPES)}"
            )
        if not group_ids:
            raise ValueError("key requires at least one group")
        key_id = _split(key)
        if key_id is None:
            raise ValueError("invalid key format")
        digest = hash_key(key, self._pepper)
        with self._lock, self._conn:
            allowed = self._application_groups(app_name)
            if allowed is None:
                self._conn.execute("INSERT INTO applications VALUES (?)", (app_name,))
                self._conn.executemany(
                    "INSERT INTO application_groups VALUES (?,?)",
                    [(app_name, g) for g in sorted(set(group_ids))],
                )
            elif not set(group_ids) <= set(allowed):
                raise ValueError("key groups must belong to application")
            row = self._conn.execute(
                "SELECT * FROM api_keys WHERE key_id = ?", (key_id,)
            ).fetchone()
            if row is not None:
                active = self._key_active_for_admin(row)
                same_hash = hmac.compare_digest(digest, str(row["key_hash"]))
                if same_hash and active:
                    return "exists"
                self._conn.execute(
                    "UPDATE api_keys SET key_hash = ?, app_name = ?, scopes = ?, "
                    "rate_limit_per_minute = ?, revoked_at = NULL WHERE key_id = ?",
                    (
                        digest,
                        app_name,
                        json.dumps(sorted(set(scopes))),
                        rate_limit_per_minute,
                        key_id,
                    ),
                )
                self._conn.execute(
                    "DELETE FROM api_key_groups WHERE key_id = ?", (key_id,)
                )
                self._conn.executemany(
                    "INSERT INTO api_key_groups (key_id, group_id) VALUES (?, ?)",
                    [(key_id, g) for g in sorted(set(group_ids))],
                )
                log.info("api_key_reactivated key_id=%s app=%s", key_id, app_name)
                return "reactivated"
            self._insert_key(
                key_id,
                digest,
                app_name,
                group_ids,
                scopes,
                rate_limit_per_minute,
                None,
            )
        log.info("api_key_ensured key_id=%s app=%s", key_id, app_name)
        return "created"

    def ensure_key_scopes(self, key_id: str, scopes: list[str]) -> bool:
        """Idempotently set a live key's scopes (narrowing allowed); no rotation."""
        if not scopes or [s for s in scopes if s not in SCOPES]:
            raise ValueError(
                f"scopes must be a non-empty subset of {', '.join(SCOPES)}"
            )
        value = json.dumps(sorted(set(scopes)))
        with self._lock, self._conn:
            changed = self._conn.execute(
                "UPDATE api_keys SET scopes = ? WHERE key_id = ? AND scopes != ?",
                (value, key_id, value),
            ).rowcount
        if changed:
            log.info("api_key_scopes_set key_id=%s scopes=%s", key_id, value)
        return bool(changed)

    def ensure_key_groups(self, key_id: str, group_ids: list[str]) -> bool:
        """Idempotently add groups to a live key (and its application); never removes.

        True when something was added. Groups must already exist.
        """
        unknown = self.unknown_group_ids(group_ids)
        if unknown:
            raise LookupError(f"unknown group: {unknown[0]}")
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT app_name FROM api_keys WHERE key_id = ?", (key_id,)
            ).fetchone()
            if row is None:
                raise LookupError("unknown key")
            app_name = str(row["app_name"])
            changed = 0
            for group_id in sorted(set(group_ids)):
                changed += self._conn.execute(
                    "INSERT OR IGNORE INTO application_groups VALUES (?, ?)",
                    (app_name, group_id),
                ).rowcount
                changed += self._conn.execute(
                    "INSERT OR IGNORE INTO api_key_groups (key_id, group_id) "
                    "VALUES (?, ?)",
                    (key_id, group_id),
                ).rowcount
        if changed:
            log.info("api_key_groups_added key_id=%s groups=%s", key_id, group_ids)
        return bool(changed)

    def _insert_key(
        self,
        key_id: str,
        key_hash: str,
        app_name: str,
        group_ids: list[str],
        scopes: list[str],
        rate_limit: int,
        rotated_from: str | None,
        expires_at: str | None = None,
    ) -> None:
        self._conn.execute(
            "INSERT INTO api_keys (key_id, app_name, key_hash, scopes, "
            "rate_limit_per_minute, created_at, rotated_from, expires_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                key_id,
                app_name,
                key_hash,
                json.dumps(sorted(set(scopes))),
                rate_limit,
                _iso(utc_now()),
                rotated_from,
                expires_at,
            ),
        )
        self._conn.executemany(
            "INSERT INTO api_key_groups (key_id, group_id) VALUES (?, ?)",
            [(key_id, g) for g in sorted(set(group_ids))],
        )

    def _audit(
        self,
        event: str,
        key_id: str,
        app_name: str,
        actor: str,
        detail: dict[str, object],
    ) -> None:
        """Append to the audit trail inside the caller's transaction."""
        self._conn.execute(
            "INSERT INTO api_key_audit (at, event, key_id, app_name, actor, detail) "
            "VALUES (?,?,?,?,?,?)",
            (_iso(utc_now()), event, key_id, app_name, actor, json.dumps(detail)),
        )

    def list_audit(
        self, app_name: str | None = None, limit: int = 100
    ) -> list[dict[str, object]]:
        """Newest first; optionally one application only."""
        where, args = ("WHERE app_name = ?", (app_name,)) if app_name else ("", ())
        rows = self._conn.execute(
            f"SELECT * FROM api_key_audit {where} ORDER BY id DESC LIMIT ?",
            (*args, max(1, min(limit, 500))),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "at": r["at"],
                "event": r["event"],
                "key_id": r["key_id"],
                "app_name": r["app_name"],
                "actor": r["actor"],
                "detail": json.loads(r["detail"]),
            }
            for r in rows
        ]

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
            "SELECT k.group_id FROM api_key_groups k JOIN application_groups a "
            "ON a.group_id=k.group_id WHERE k.key_id=? AND a.app_name=? "
            "ORDER BY k.group_id",
            (row["key_id"], row["app_name"]),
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
            expires_at=row["expires_at"],
        )

    def set_key_groups(
        self, key_id: str, group_ids: list[str], actor: str = "system"
    ) -> KeyInfo:
        if not group_ids:
            raise ValueError("key requires at least one group")
        unknown = self.unknown_group_ids(group_ids)
        if unknown:
            raise LookupError(f"unknown group: {unknown[0]}")
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT * FROM api_keys WHERE key_id = ?", (key_id,)
            ).fetchone()
            if row is None:
                raise LookupError("unknown key")
            if not self._key_active_for_admin(row):
                raise RuntimeError("key revoked")
            app_name = str(row["app_name"])
            allowed = self._application_groups(app_name)
            normalized = sorted(set(group_ids))
            if allowed is None:
                self._conn.execute("INSERT INTO applications VALUES (?)", (app_name,))
                self._conn.executemany(
                    "INSERT INTO application_groups VALUES (?,?)",
                    [(app_name, g) for g in normalized],
                )
            else:
                self._conn.execute(
                    "DELETE FROM application_groups WHERE app_name=?", (app_name,)
                )
                self._conn.executemany(
                    "INSERT INTO application_groups VALUES (?,?)",
                    [(app_name, g) for g in normalized],
                )
            self._conn.execute("DELETE FROM api_key_groups WHERE key_id = ?", (key_id,))
            self._conn.executemany(
                "INSERT INTO api_key_groups (key_id, group_id) VALUES (?, ?)",
                [(key_id, g) for g in normalized],
            )
            self._audit(
                "key_groups_changed", key_id, app_name, actor, {"group_ids": normalized}
            )
            row = self._conn.execute(
                "SELECT * FROM api_keys WHERE key_id = ?", (key_id,)
            ).fetchone()
        assert row is not None
        return self._info(row)

    def revoke_key(self, key_id: str, actor: str = "system") -> bool:
        """True when a live key (or one in its rotation grace) was revoked now; False
        if unknown or already revoked."""
        with self._lock, self._conn:
            cur = self._conn.execute(
                "UPDATE api_keys SET revoked_at = ? "
                "WHERE key_id = ? AND (revoked_at IS NULL OR revoked_at > ?)",
                (_iso(utc_now()), key_id, _iso(utc_now())),
            )
            if cur.rowcount:
                app = self._conn.execute(
                    "SELECT app_name FROM api_keys WHERE key_id = ?", (key_id,)
                ).fetchone()[0]
                self._audit("key_revoked", key_id, app, actor, {})
        if cur.rowcount:
            log.info("api_key_revoked key_id=%s", key_id)
        return bool(cur.rowcount)

    def rotate_key(
        self, key_id: str, grace_seconds: int = 0, actor: str = "system"
    ) -> IssuedKey | None:
        """Issue a replacement (same app/groups/scopes/limit) and schedule the old
        key's revocation in one transaction: now, or after `grace_seconds` so a
        deployed app can switch keys without downtime. None when the key is unknown
        or already revoked/rotated."""
        if grace_seconds < 0:
            raise ValueError("grace_seconds must be >= 0")
        new_id = secrets.token_hex(8)
        new_key = f"{KEY_PREFIX}{new_id}.{secrets.token_urlsafe(32)}"
        with self._lock, self._conn:
            old = self._conn.execute(
                "SELECT * FROM api_keys WHERE key_id = ? AND revoked_at IS NULL "
                "AND (expires_at IS NULL OR expires_at > ?)",
                (key_id, _iso(utc_now())),
            ).fetchone()
            if old is None:
                return None
            info = self._info(old)
            self._conn.execute(
                "UPDATE api_keys SET revoked_at = ? WHERE key_id = ?",
                (_iso(utc_now() + timedelta(seconds=grace_seconds)), key_id),
            )
            self._insert_key(
                new_id,
                hash_key(new_key, self._pepper),
                info.app_name,
                list(info.group_ids),
                list(info.scopes),
                info.rate_limit_per_minute,
                key_id,
                info.expires_at,  # rotation never extends a key's lifetime
            )
            self._audit(
                "key_rotated",
                key_id,
                info.app_name,
                actor,
                {"new_key_id": new_id, "grace_seconds": grace_seconds},
            )
        log.info(
            "api_key_rotated key_id=%s new_key_id=%s grace_s=%d",
            key_id,
            new_id,
            grace_seconds,
        )
        return IssuedKey(key_id=new_id, key=new_key)

    # --- verification -----------------------------------------------------------

    def authenticate(
        self, key: str, scope: Scope, client: str = "unknown"
    ) -> Principal:
        """Raise AuthError unless `key` is live, has `scope` and is within its limit.
        `client` (e.g. source IP) scopes the failed-attempt limit."""
        try:
            self._failures.check(client)
        except AuthError as exc:
            self._deny(exc.code, None, exc.retry_after)
        key_id = _split(key)
        row = None
        if key_id is not None:
            row = self._conn.execute(
                "SELECT * FROM api_keys WHERE key_id = ?", (key_id,)
            ).fetchone()
        # Hash even for unknown ids so timing does not reveal which ids exist.
        digest = hash_key(key, self._pepper)
        if row is None or not hmac.compare_digest(digest, row["key_hash"]):
            self._failures.record(client)
            self._deny("invalid_key", None)
        assert row is not None and key_id is not None
        if row["revoked_at"] is not None and row["revoked_at"] <= _iso(utc_now()):
            self._failures.record(client)
            self._deny("revoked", key_id)
        if row["expires_at"] is not None and row["expires_at"] <= _iso(utc_now()):
            self._failures.record(client)
            self._deny("expired", key_id)
        limit, bucket = int(row["rate_limit_per_minute"]), key_id
        if scope == "logs":
            # A console polls every few seconds; it must not eat the search limit.
            limit, bucket = max(limit, LOGS_RATE_PER_MINUTE), f"logs:{key_id}"
        try:
            self._limiter.check(bucket, limit)
        except AuthError as exc:
            self._deny(exc.code, key_id, exc.retry_after)
        info = self._info(row)
        if scope not in info.scopes or not info.group_ids:
            self._deny("insufficient_scope", key_id)
        over_budget = (
            scope != "logs"  # reading logs costs nothing and explains the overrun
            and self._daily_budget > 0
            and self.spent_today(key_id) >= self._daily_budget
        )
        if over_budget:
            self._deny("budget_exceeded", key_id, _seconds_to_utc_midnight())
        return Principal(
            kind="api_key",
            id=key_id,
            owner_id=None,
            group_ids=frozenset(info.group_ids),
            scopes=frozenset(info.scopes),
            app_name=str(row["app_name"]),
        )

    def spent_today(self, key_id: str) -> float:
        with self._lock:
            row = self._conn.execute(
                "SELECT cost_usd FROM key_usage WHERE key_id = ? AND day = ?",
                (key_id, _today()),
            ).fetchone()
        return float(row[0]) if row else 0.0

    def record_usage(self, key_id: str, cost_usd: float) -> None:
        """Dopisz jedno żądanie i jego koszt do dzisiejszego licznika klucza."""
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO key_usage (key_id, day, cost_usd, requests) "
                "VALUES (?, ?, ?, 1) ON CONFLICT(key_id, day) DO UPDATE SET "
                "cost_usd = cost_usd + excluded.cost_usd, requests = requests + 1",
                (key_id, _today(), max(0.0, cost_usd)),
            )

    @staticmethod
    def _deny(
        code: str, key_id: str | None, retry_after: int | None = None
    ) -> NoReturn:
        log.warning("auth_denied reason=%s key_id=%s", code, key_id or "-")
        raise AuthError(code, retry_after)
