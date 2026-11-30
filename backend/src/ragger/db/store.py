"""documents + ingest_jobs (schema.sql)."""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from ragger.contracts.ingest import Document, IngestJobTrace, JobStatus
from ragger.db.migrations import migrate

LOCAL_OWNER = "local"
TRASH_RETENTION_DAYS = 30


def utc_now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None or dt.utcoffset() != UTC.utcoffset(dt):
        raise ValueError("timestamps must be UTC")
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(value: str) -> datetime:
    if value.endswith("Z"):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("timestamps must be UTC")
    return dt


class IngestStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()

    def init_schema(self) -> None:
        migrate(self._conn)

    def close(self) -> None:
        self._conn.close()

    def fail_incomplete_jobs(self) -> int:
        """Mark jobs interrupted by process restart (in-memory queue/index lost)."""
        updated_at = _iso(utc_now())
        counts: list[int] = []

        def work() -> None:
            cur = self._conn.execute(
                """
                UPDATE ingest_jobs
                SET status = 'failed', error_code = 'interrupted', updated_at = ?
                WHERE status IN ('queued', 'parsing', 'chunking', 'indexing')
                """,
                (updated_at,),
            )
            counts.append(cur.rowcount)

        self._run_tx(work)
        return counts[0] if counts else 0

    def latest_job_for_doc(self, doc_id: UUID) -> JobStatus | None:
        row = self._conn.execute(
            """
            SELECT * FROM ingest_jobs
            WHERE doc_id = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (str(doc_id),),
        ).fetchone()
        if row is None:
            return None
        return _row_to_status(row)

    def queue_document(
        self,
        *,
        doc_id: UUID,
        job_id: UUID,
        batch_id: UUID,
        filename: str,
        title: str,
        content_hash: str,
        storage_key: str,
        created_at: datetime,
    ) -> None:
        now = _iso(created_at)

        def work() -> None:
            self._conn.execute(
                """
                INSERT INTO documents
                (doc_id, filename, title, content_hash, owner_id, group_ids,
                 storage_key, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(doc_id),
                    filename,
                    title,
                    content_hash,
                    LOCAL_OWNER,
                    json.dumps([]),
                    storage_key,
                    now,
                ),
            )
            self._conn.execute(
                """
                INSERT INTO ingest_jobs
                (job_id, batch_id, doc_id, status, chunks_count, error_code,
                 created_at, updated_at)
                VALUES (?, ?, ?, 'queued', 0, NULL, ?, ?)
                """,
                (str(job_id), str(batch_id), str(doc_id), now, now),
            )

        self._run_tx(work)

    def get_document_by_external_id(
        self, external_id: str, owner_id: str = LOCAL_OWNER
    ) -> Document | None:
        row = self._conn.execute(
            """
            SELECT * FROM documents
            WHERE external_id = ? AND owner_id = ?
            """,
            (external_id, owner_id),
        ).fetchone()
        return None if row is None else _row_to_document(row)

    def plan_record_ingest(
        self,
        *,
        external_id: str,
        title: str,
        content_hash: str,
        batch_id: UUID,
        owner_id: str = LOCAL_OWNER,
    ) -> tuple[UUID, UUID | None, Literal["queued", "unchanged"]]:
        """Upsert logical record doc; queue job when content changed."""
        existing = self.get_document_by_external_id(external_id, owner_id)
        if existing is not None:
            if existing.deleted_at is not None:
                raise ValueError("record_in_trash")
            if existing.content_hash == content_hash:
                return existing.doc_id, None, "unchanged"

        doc_id = existing.doc_id if existing is not None else uuid4()
        job_id = uuid4()
        now = _iso(utc_now())
        filename = f"{external_id}.md"
        storage_key = f"records/{doc_id}.md"

        def work() -> None:
            if existing is None:
                self._conn.execute(
                    """
                    INSERT INTO documents
                    (doc_id, filename, title, content_hash, owner_id, group_ids,
                     storage_key, created_at, external_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(doc_id),
                        filename,
                        title,
                        content_hash,
                        owner_id,
                        json.dumps([]),
                        storage_key,
                        now,
                        external_id,
                    ),
                )
            else:
                self._conn.execute(
                    """
                    UPDATE documents
                    SET title = ?, content_hash = ?, filename = ?
                    WHERE doc_id = ?
                    """,
                    (title, content_hash, filename, str(doc_id)),
                )
            self._conn.execute(
                """
                INSERT INTO ingest_jobs
                (job_id, batch_id, doc_id, status, chunks_count, error_code,
                 created_at, updated_at)
                VALUES (?, ?, ?, 'queued', 0, NULL, ?, ?)
                """,
                (str(job_id), str(batch_id), str(doc_id), now, now),
            )

        self._run_tx(work)
        return doc_id, job_id, "queued"

    def get_job(self, job_id: UUID) -> JobStatus | None:
        row = self._conn.execute(
            "SELECT * FROM ingest_jobs WHERE job_id = ?", (str(job_id),)
        ).fetchone()
        if row is None:
            return None
        return _row_to_status(row)

    def get_job_status_for_doc(self, doc_id: UUID) -> str | None:
        row = self._conn.execute(
            """
            SELECT status FROM ingest_jobs
            WHERE doc_id = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (str(doc_id),),
        ).fetchone()
        return None if row is None else str(row["status"])

    def document_owned_by(self, doc_id: UUID, owner_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM documents WHERE doc_id = ? AND owner_id = ?",
            (str(doc_id), owner_id),
        ).fetchone()
        return row is not None

    def document_deleted_at(self, doc_id: UUID, owner_id: str) -> datetime | None:
        row = self._conn.execute(
            "SELECT deleted_at FROM documents WHERE doc_id = ? AND owner_id = ?",
            (str(doc_id), owner_id),
        ).fetchone()
        if row is None:
            return None
        raw = row["deleted_at"]
        if raw is None:
            return None
        return _parse_iso(str(raw))

    def soft_delete_document(
        self, doc_id: UUID, owner_id: str, *, deleted_at: datetime
    ) -> bool:
        stamp = _iso(deleted_at)
        found = False

        def work() -> None:
            nonlocal found
            cur = self._conn.execute(
                """
                UPDATE documents
                SET deleted_at = ?
                WHERE doc_id = ? AND owner_id = ? AND deleted_at IS NULL
                """,
                (stamp, str(doc_id), owner_id),
            )
            found = cur.rowcount == 1

        self._run_tx(work)
        return found

    def restore_document(self, doc_id: UUID, owner_id: str) -> bool:
        found = False

        def work() -> None:
            nonlocal found
            cur = self._conn.execute(
                """
                UPDATE documents
                SET deleted_at = NULL
                WHERE doc_id = ? AND owner_id = ? AND deleted_at IS NOT NULL
                """,
                (str(doc_id), owner_id),
            )
            found = cur.rowcount == 1

        self._run_tx(work)
        return found

    def document_storage_key(self, doc_id: UUID) -> str | None:
        row = self._conn.execute(
            "SELECT storage_key FROM documents WHERE doc_id = ?", (str(doc_id),)
        ).fetchone()
        return None if row is None else str(row["storage_key"])

    def purge_document(self, doc_id: UUID, owner_id: str) -> bool:
        found = False

        def work() -> None:
            nonlocal found
            row = self._conn.execute(
                "SELECT 1 FROM documents WHERE doc_id = ? AND owner_id = ?",
                (str(doc_id), owner_id),
            ).fetchone()
            if row is None:
                return
            self._conn.execute(
                "DELETE FROM ingest_jobs WHERE doc_id = ?", (str(doc_id),)
            )
            cur = self._conn.execute(
                "DELETE FROM documents WHERE doc_id = ? AND owner_id = ?",
                (str(doc_id), owner_id),
            )
            found = cur.rowcount == 1

        self._run_tx(work)
        return found

    def expired_trash_doc_ids(self, *, before: datetime | None = None) -> list[UUID]:
        cutoff = before or (utc_now() - timedelta(days=TRASH_RETENTION_DAYS))
        stamp = _iso(cutoff)
        rows = self._conn.execute(
            """
            SELECT doc_id FROM documents
            WHERE deleted_at IS NOT NULL AND deleted_at < ?
            ORDER BY doc_id
            """,
            (stamp,),
        ).fetchall()
        return [UUID(r["doc_id"]) for r in rows]

    def get_document(self, doc_id: UUID, owner_id: str) -> Document | None:
        row = self._conn.execute(
            "SELECT * FROM documents WHERE doc_id = ? AND owner_id = ?",
            (str(doc_id), owner_id),
        ).fetchone()
        return None if row is None else _row_to_document(row)

    def list_documents(
        self, owner_id: str, *, include_deleted: bool = False
    ) -> list[Document]:
        if include_deleted:
            rows = self._conn.execute(
                """
                SELECT * FROM documents
                WHERE owner_id = ?
                ORDER BY created_at DESC, doc_id
                """,
                (owner_id,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """
                SELECT * FROM documents
                WHERE owner_id = ? AND deleted_at IS NULL
                ORDER BY created_at DESC, doc_id
                """,
                (owner_id,),
            ).fetchall()
        return [_row_to_document(r) for r in rows]

    def document_ids(self) -> list[UUID]:
        rows = self._conn.execute("SELECT doc_id FROM documents ORDER BY doc_id")
        return [UUID(r["doc_id"]) for r in rows.fetchall()]

    def document_groups(self, doc_id: UUID) -> tuple[str, ...]:
        row = self._conn.execute(
            "SELECT group_ids FROM documents WHERE doc_id = ?", (str(doc_id),)
        ).fetchone()
        return () if row is None else tuple(json.loads(row["group_ids"]))

    def set_document_groups(self, doc_id: UUID, group_ids: list[str]) -> bool:
        found = False

        def work() -> None:
            nonlocal found
            cur = self._conn.execute(
                "UPDATE documents SET group_ids = ? WHERE doc_id = ?",
                (json.dumps(sorted(set(group_ids))), str(doc_id)),
            )
            found = cur.rowcount == 1

        self._run_tx(work)
        return found

    def document_title(self, doc_id: UUID) -> str | None:
        row = self._conn.execute(
            "SELECT title FROM documents WHERE doc_id = ?", (str(doc_id),)
        ).fetchone()
        return None if row is None else str(row["title"])

    def job_doc_path(self, job_id: UUID, data_dir: Path) -> Path | None:
        row = self._conn.execute(
            """
            SELECT d.storage_key
            FROM ingest_jobs j
            JOIN documents d ON d.doc_id = j.doc_id
            WHERE j.job_id = ?
            """,
            (str(job_id),),
        ).fetchone()
        if row is None:
            return None
        key = str(row["storage_key"])
        resolved = (data_dir / key).resolve()
        base = data_dir.resolve()
        try:
            resolved.relative_to(base)
        except ValueError:
            return None
        if ".." in key:
            return None
        return resolved

    def update_job(
        self,
        job_id: UUID,
        *,
        status: str,
        chunks_count: int | None = None,
        error_code: str | None = None,
        trace: IngestJobTrace | None = None,
        touch_trace: bool = False,
    ) -> JobStatus | None:
        updated_at = _iso(utc_now())
        current = self.get_job(job_id)
        if current is None:
            return None
        count = current.chunks_count if chunks_count is None else chunks_count
        trace_json = json.dumps(trace.model_dump()) if touch_trace and trace else None
        use_trace = touch_trace

        def work() -> None:
            if use_trace:
                self._conn.execute(
                    """
                    UPDATE ingest_jobs
                    SET status = ?, chunks_count = ?, error_code = ?, updated_at = ?,
                        trace = ?
                    WHERE job_id = ?
                    """,
                    (status, count, error_code, updated_at, trace_json, str(job_id)),
                )
            else:
                self._conn.execute(
                    """
                    UPDATE ingest_jobs
                    SET status = ?, chunks_count = ?, error_code = ?, updated_at = ?
                    WHERE job_id = ?
                    """,
                    (status, count, error_code, updated_at, str(job_id)),
                )

        self._run_tx(work)
        return self.get_job(job_id)

    _ACTIVE = frozenset({"queued", "parsing", "chunking", "indexing"})

    def request_job_cancel(self, job_id: UUID) -> JobStatus | None:
        current = self.get_job(job_id)
        if current is None:
            return None
        if current.status not in self._ACTIVE:
            return current
        updated_at = _iso(utc_now())

        def work() -> None:
            if current.status == "queued":
                self._conn.execute(
                    """
                    UPDATE ingest_jobs
                    SET cancel_requested = 1, status = 'failed',
                        error_code = 'cancelled', updated_at = ?
                    WHERE job_id = ?
                    """,
                    (updated_at, str(job_id)),
                )
            else:
                self._conn.execute(
                    """
                    UPDATE ingest_jobs
                    SET cancel_requested = 1, updated_at = ?
                    WHERE job_id = ?
                    """,
                    (updated_at, str(job_id)),
                )

        self._run_tx(work)
        return self.get_job(job_id)

    def _run_tx(self, fn: Callable[[], None]) -> None:
        with self._lock:
            try:
                fn()
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise


def _row_to_document(row: sqlite3.Row) -> Document:
    deleted_raw = row["deleted_at"] if "deleted_at" in row.keys() else None
    deleted_at = None if deleted_raw is None else _parse_iso(str(deleted_raw))
    external_raw = row["external_id"] if "external_id" in row.keys() else None
    return Document(
        doc_id=UUID(row["doc_id"]),
        filename=str(row["filename"]),
        title=str(row["title"]),
        content_hash=str(row["content_hash"]),
        owner_id=str(row["owner_id"]),
        group_ids=list(json.loads(row["group_ids"])),
        storage_key=str(row["storage_key"]),
        created_at=_parse_iso(str(row["created_at"])),
        deleted_at=deleted_at,
        external_id=None if external_raw is None else str(external_raw),
    )


def _row_to_status(row: sqlite3.Row) -> JobStatus:
    raw_trace = row["trace"] if "trace" in row.keys() else None
    trace = IngestJobTrace.model_validate(json.loads(raw_trace)) if raw_trace else None
    cancel_req = (
        bool(row["cancel_requested"]) if "cancel_requested" in row.keys() else False
    )
    return JobStatus(
        job_id=UUID(row["job_id"]),
        batch_id=UUID(row["batch_id"]),
        doc_id=UUID(row["doc_id"]),
        status=row["status"],
        chunks_count=int(row["chunks_count"]),
        error_code=row["error_code"],
        created_at=_parse_iso(row["created_at"]),
        updated_at=_parse_iso(row["updated_at"]),
        trace=trace,
        cancel_requested=cancel_req,
    )
