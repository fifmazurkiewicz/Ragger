"""Ordered SQLite migrations tracked by PRAGMA user_version."""

from __future__ import annotations

import sqlite3
from pathlib import Path

CONTRACTS = Path(__file__).resolve().parents[1] / "contracts"
# version -> script; v1 = documents + ingest_jobs (SH-11), v2 = auth (AUTH-01)
MIGRATIONS: tuple[tuple[int, str], ...] = (
    (1, "schema.sql"),
    (2, "auth_schema.sql"),
    (3, "applications_schema.sql"),
    (4, "ingest_trace.sql"),
    (5, "ingest_cancel.sql"),
    (6, "ingest_trash.sql"),
    (7, "ingest_records.sql"),
)


def _documents_has_column(conn: sqlite3.Connection, name: str) -> bool:
    rows = conn.execute("PRAGMA table_info(documents)").fetchall()
    return any(row[1] == name for row in rows)


def _ingest_jobs_has_column(conn: sqlite3.Connection, name: str) -> bool:
    rows = conn.execute("PRAGMA table_info(ingest_jobs)").fetchall()
    return any(row[1] == name for row in rows)


def _ingest_jobs_has_trace(conn: sqlite3.Connection) -> bool:
    return _ingest_jobs_has_column(conn, "trace")


def migrate(conn: sqlite3.Connection) -> None:
    version = int(conn.execute("PRAGMA user_version").fetchone()[0])
    if (
        version == 0
        and conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='documents'"
        ).fetchone()
    ):
        version = 1  # database created before versioning
        conn.execute("PRAGMA user_version=1")
    for target, script in MIGRATIONS:
        if target > version:
            if target == 4 and _ingest_jobs_has_trace(conn):
                conn.execute(f"PRAGMA user_version={target}")
                continue
            if target == 5 and _ingest_jobs_has_column(conn, "cancel_requested"):
                conn.execute(f"PRAGMA user_version={target}")
                continue
            if target == 6 and _documents_has_column(conn, "deleted_at"):
                conn.execute(f"PRAGMA user_version={target}")
                continue
            if target == 7 and _documents_has_column(conn, "external_id"):
                conn.execute(f"PRAGMA user_version={target}")
                continue
            conn.executescript((CONTRACTS / script).read_text())
            conn.execute(f"PRAGMA user_version={target}")
    conn.commit()
