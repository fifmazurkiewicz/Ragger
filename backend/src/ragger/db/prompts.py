"""SQLite overrides for editable prompts (Admin UI)."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from ragger.db.migrations import migrate
from ragger.db.store import _iso, utc_now

EDITABLE_PROMPTS: tuple[str, ...] = (
    "answer",
    "query_rewrite",
    "query_normalize",
    "decompose",
    "drex_noul",
)


class PromptOverrideStore:
    def __init__(self, path: Path) -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False, timeout=5.0)
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        migrate(self._conn)

    def close(self) -> None:
        self._conn.close()

    def get(self, name: str) -> str | None:
        row = self.get_row(name)
        return None if row is None else row[0]

    def get_row(self, name: str) -> tuple[str, str] | None:
        """Return (body, updated_at) when an override exists."""
        if name not in EDITABLE_PROMPTS:
            return None
        row = self._conn.execute(
            "SELECT body, updated_at FROM prompt_overrides WHERE name = ?", (name,)
        ).fetchone()
        if row is None:
            return None
        return (str(row["body"]), str(row["updated_at"]))

    def list_overrides(self) -> dict[str, str]:
        rows = self._conn.execute(
            "SELECT name, body FROM prompt_overrides ORDER BY name"
        ).fetchall()
        return {str(r["name"]): str(r["body"]) for r in rows}

    def put(self, name: str, body: str) -> str:
        if name not in EDITABLE_PROMPTS:
            raise ValueError("unknown prompt")
        text = body.strip()
        if not text:
            raise ValueError("empty prompt")
        updated = _iso(utc_now())
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO prompt_overrides (name, body, updated_at) VALUES (?,?,?) "
                "ON CONFLICT(name) DO UPDATE SET body = excluded.body, "
                "updated_at = excluded.updated_at",
                (name, text, updated),
            )
        return updated

    def delete(self, name: str) -> bool:
        if name not in EDITABLE_PROMPTS:
            raise ValueError("unknown prompt")
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM prompt_overrides WHERE name = ?", (name,)
            )
        return bool(cur.rowcount)
