"""documents + ingest_jobs (schema.sql)."""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from ragger.contracts.conversations import ConversationSummary, ConversationTurn
from ragger.contracts.ingest import Document, IngestJobTrace, JobStatus
from ragger.db.migrations import migrate

LOCAL_OWNER = "local"
TRASH_RETENTION_DAYS = 30
NEW_CONVERSATION_TITLE = "Nowa rozmowa"
IDEMPOTENCY_TTL = timedelta(hours=24)


def _groups_json(group_ids: Sequence[str]) -> str:
    """Canonical stored form of documents.group_ids (sorted, unique)."""
    return json.dumps(sorted(set(group_ids)))


def utc_now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None or dt.utcoffset() != UTC.utcoffset(dt):
        raise ValueError("timestamps must be UTC")
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _iso_us_at(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _iso_us() -> str:
    """UTC with microseconds: conversations are ordered by last activity."""
    return _iso_us_at(datetime.now(UTC))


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
        group_ids: Sequence[str] = (),
        metadata: Mapping[str, str] | None = None,
    ) -> None:
        now = _iso(created_at)

        def work() -> None:
            self._conn.execute(
                """
                INSERT INTO documents
                (doc_id, filename, title, content_hash, owner_id, group_ids,
                 storage_key, created_at, updated_at, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(doc_id),
                    filename,
                    title,
                    content_hash,
                    LOCAL_OWNER,
                    _groups_json(group_ids),
                    storage_key,
                    now,
                    now,
                    json.dumps(dict(metadata or {}), sort_keys=True),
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

    def completed_job_count(self, doc_id: UUID) -> int:
        row = self._conn.execute(
            """
            SELECT COUNT(*) AS n FROM ingest_jobs
            WHERE doc_id = ? AND status = 'completed'
            """,
            (str(doc_id),),
        ).fetchone()
        return 0 if row is None else int(row["n"])

    def queue_document_version(
        self,
        *,
        doc_id: UUID,
        job_id: UUID,
        batch_id: UUID,
        filename: str,
        title: str,
        content_hash: str,
        created_at: datetime,
    ) -> None:
        """ING-09 thin: re-ingest job for existing doc_id; metadata updated in place."""
        now = _iso(created_at)

        def work() -> None:
            cur = self._conn.execute(
                """
                UPDATE documents
                SET filename = ?, title = ?, content_hash = ?, updated_at = ?
                WHERE doc_id = ? AND owner_id = ?
                """,
                (filename, title, content_hash, now, str(doc_id), LOCAL_OWNER),
            )
            if cur.rowcount != 1:
                raise LookupError("document not found")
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

    def active_document_by_filename(
        self, owner_id: str, filename: str, group_ids: Sequence[str] = ()
    ) -> UUID | None:
        """Active (not in trash) document with this basename in the same target
        (exact group set), most recently created."""
        row = self._conn.execute(
            """
            SELECT doc_id FROM documents
            WHERE owner_id = ? AND filename = ? AND group_ids = ?
              AND deleted_at IS NULL
            ORDER BY created_at DESC, rowid DESC
            LIMIT 1
            """,
            (owner_id, filename, _groups_json(group_ids)),
        ).fetchone()
        return None if row is None else UUID(row["doc_id"])

    def list_completed_version_jobs(self, doc_id: UUID) -> list[JobStatus]:
        rows = self._conn.execute(
            """
            SELECT * FROM ingest_jobs
            WHERE doc_id = ? AND status = 'completed'
            ORDER BY created_at ASC, rowid ASC
            """,
            (str(doc_id),),
        ).fetchall()
        return [_row_to_status(row) for row in rows]

    def unchanged_document(
        self,
        owner_id: str,
        filename: str,
        content_hash: str,
        group_ids: Sequence[str] = (),
    ) -> UUID | None:
        """ING-09: active document with this name and content whose ingest completed.

        A failed or still-running ingest does not count: re-uploading retries it."""
        row = self._conn.execute(
            """
            SELECT d.doc_id FROM documents d
            WHERE d.owner_id = ? AND d.filename = ? AND d.content_hash = ?
              AND d.group_ids = ? AND d.deleted_at IS NULL
              AND (SELECT j.status FROM ingest_jobs j WHERE j.doc_id = d.doc_id
                   ORDER BY j.created_at DESC, j.rowid DESC LIMIT 1) = 'completed'
            ORDER BY d.created_at DESC, d.rowid DESC LIMIT 1
            """,
            (owner_id, filename, content_hash, _groups_json(group_ids)),
        ).fetchone()
        return None if row is None else UUID(row["doc_id"])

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

    def document_in_trash(self, doc_id: UUID) -> bool:
        """True when the document row exists and is in the trash (any owner)."""
        row = self._conn.execute(
            "SELECT deleted_at FROM documents WHERE doc_id = ?", (str(doc_id),)
        ).fetchone()
        return row is not None and row["deleted_at"] is not None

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
                SET deleted_at = ?, updated_at = ?
                WHERE doc_id = ? AND owner_id = ? AND deleted_at IS NULL
                """,
                (stamp, stamp, str(doc_id), owner_id),
            )
            found = cur.rowcount == 1

        self._run_tx(work)
        return found

    def restore_document(self, doc_id: UUID, owner_id: str) -> bool:
        found = False
        stamp = _iso(utc_now())

        def work() -> None:
            nonlocal found
            cur = self._conn.execute(
                """
                UPDATE documents
                SET deleted_at = NULL, updated_at = ?
                WHERE doc_id = ? AND owner_id = ? AND deleted_at IS NOT NULL
                """,
                (stamp, str(doc_id), owner_id),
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

    def document_ids_for_group(self, group_id: str) -> list[UUID]:
        rows = self._conn.execute(
            "SELECT DISTINCT d.doc_id FROM documents d, json_each(d.group_ids) g "
            "WHERE g.value = ? ORDER BY d.doc_id",
            (group_id,),
        ).fetchall()
        return [UUID(str(r["doc_id"])) for r in rows]

    def purge_document_any_owner(self, doc_id: UUID) -> bool:
        found = False

        def work() -> None:
            nonlocal found
            self._conn.execute(
                "DELETE FROM ingest_jobs WHERE doc_id = ?", (str(doc_id),)
            )
            cur = self._conn.execute(
                "DELETE FROM documents WHERE doc_id = ?", (str(doc_id),)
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

    def record_document(
        self, owner_id: str, external_id: str
    ) -> tuple[UUID, str, bool] | None:
        """(doc_id, content_hash, in_trash) for a record, if it exists."""
        row = self._conn.execute(
            """
            SELECT d.doc_id, d.content_hash, d.deleted_at
            FROM record_keys r JOIN documents d ON d.doc_id = r.doc_id
            WHERE r.owner_id = ? AND r.external_id = ?
            """,
            (owner_id, external_id),
        ).fetchone()
        if row is None:
            return None
        return (
            UUID(row["doc_id"]),
            str(row["content_hash"]),
            row["deleted_at"] is not None,
        )

    def link_record(self, owner_id: str, external_id: str, doc_id: UUID) -> None:
        def work() -> None:
            self._conn.execute(
                "INSERT INTO record_keys (owner_id, external_id, doc_id) "
                "VALUES (?, ?, ?)",
                (owner_id, external_id, str(doc_id)),
            )

        self._run_tx(work)

    def update_record_content(
        self, doc_id: UUID, *, title: str, content_hash: str
    ) -> None:
        def work() -> None:
            self._conn.execute(
                "UPDATE documents SET title = ?, content_hash = ? WHERE doc_id = ?",
                (title, content_hash, str(doc_id)),
            )

        self._run_tx(work)

    # --- API-09: conversations (always scoped by owner_key) -------------------------

    def create_conversation(self, owner_key: str, title: str) -> UUID:
        conversation_id = uuid4()
        now = _iso_us()

        def work() -> None:
            self._conn.execute(
                "INSERT INTO conversations "
                "(conversation_id, owner_key, title, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (str(conversation_id), owner_key, title, now, now),
            )

        self._run_tx(work)
        return conversation_id

    def _summary(self, row: sqlite3.Row) -> ConversationSummary:
        return ConversationSummary(
            conversation_id=UUID(row["conversation_id"]),
            title=str(row["title"]),
            created_at=_parse_iso(str(row["created_at"])),
            updated_at=_parse_iso(str(row["updated_at"])),
            turns=int(row["turns"]),
        )

    def list_conversations(
        self, owner_key: str, limit: int = 100
    ) -> list[ConversationSummary]:
        rows = self._conn.execute(
            """
            SELECT c.*, (SELECT COUNT(*) FROM conversation_turns t
                         WHERE t.conversation_id = c.conversation_id) AS turns
            FROM conversations c WHERE c.owner_key = ?
            ORDER BY c.updated_at DESC, c.conversation_id LIMIT ?
            """,
            (owner_key, limit),
        ).fetchall()
        return [self._summary(r) for r in rows]

    def get_conversation(
        self, owner_key: str, conversation_id: UUID
    ) -> tuple[ConversationSummary, list[ConversationTurn]] | None:
        row = self._conn.execute(
            """
            SELECT c.*, (SELECT COUNT(*) FROM conversation_turns t
                         WHERE t.conversation_id = c.conversation_id) AS turns
            FROM conversations c WHERE c.conversation_id = ? AND c.owner_key = ?
            """,
            (str(conversation_id), owner_key),
        ).fetchone()
        if row is None:
            return None
        turns = self._conn.execute(
            "SELECT * FROM conversation_turns WHERE conversation_id = ? ORDER BY seq",
            (str(conversation_id),),
        ).fetchall()
        return self._summary(row), [
            ConversationTurn(
                seq=int(t["seq"]),
                question=str(t["question"]),
                answer=str(t["answer"]),
                abstain=bool(t["abstain"]),
                trace_id=None if t["trace_id"] is None else str(t["trace_id"]),
                created_at=_parse_iso(str(t["created_at"])),
            )
            for t in turns
        ]

    def conversation_messages(
        self, owner_key: str, conversation_id: UUID, limit: int = 5
    ) -> list[tuple[str, str]] | None:
        """Last `limit` messages as (role, content), oldest first; None if not owned."""
        found = self.get_conversation(owner_key, conversation_id)
        if found is None:
            return None
        messages: list[tuple[str, str]] = []
        for turn in found[1]:
            messages.append(("user", turn.question))
            messages.append(("assistant", turn.answer))
        return messages[-limit:]

    def add_turn(
        self,
        owner_key: str,
        conversation_id: UUID,
        *,
        question: str,
        answer: str,
        abstain: bool,
        trace_id: str | None,
    ) -> bool:
        stored = False

        def work() -> None:
            nonlocal stored
            row = self._conn.execute(
                "SELECT title FROM conversations "
                "WHERE conversation_id = ? AND owner_key = ?",
                (str(conversation_id), owner_key),
            ).fetchone()
            if row is None:
                return
            seq = int(
                self._conn.execute(
                    "SELECT COALESCE(MAX(seq), 0) + 1 FROM conversation_turns "
                    "WHERE conversation_id = ?",
                    (str(conversation_id),),
                ).fetchone()[0]
            )
            now = _iso_us()
            self._conn.execute(
                "INSERT INTO conversation_turns "
                "(conversation_id, seq, question, answer, abstain, trace_id, "
                "created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    str(conversation_id),
                    seq,
                    question,
                    answer,
                    int(abstain),
                    trace_id,
                    now,
                ),
            )
            title = row["title"]
            if seq == 1 and title == NEW_CONVERSATION_TITLE:
                title = question.strip()[:80] or NEW_CONVERSATION_TITLE
            self._conn.execute(
                "UPDATE conversations SET updated_at = ?, title = ? "
                "WHERE conversation_id = ?",
                (now, title, str(conversation_id)),
            )
            stored = True

        self._run_tx(work)
        return stored

    def delete_conversation(self, owner_key: str, conversation_id: UUID) -> bool:
        deleted = False

        def work() -> None:
            nonlocal deleted
            cur = self._conn.execute(
                "DELETE FROM conversations WHERE conversation_id = ? AND owner_key = ?",
                (str(conversation_id), owner_key),
            )
            deleted = cur.rowcount == 1

        self._run_tx(work)
        return deleted

    # --- API-03: Idempotency-Key (owner-scoped, expires after IDEMPOTENCY_TTL) -----

    def get_idempotent(self, owner_key: str, key: str) -> tuple[str, str] | None:
        """(fingerprint, response JSON) of a non-expired key for this owner."""
        cutoff = _iso_us_at(datetime.now(UTC) - IDEMPOTENCY_TTL)
        row = self._conn.execute(
            "SELECT fingerprint, response FROM idempotency_keys "
            "WHERE owner_key = ? AND idem_key = ? AND created_at >= ?",
            (owner_key, key, cutoff),
        ).fetchone()
        return None if row is None else (str(row["fingerprint"]), str(row["response"]))

    def save_idempotent(
        self, owner_key: str, key: str, fingerprint: str, response: str
    ) -> None:
        now = datetime.now(UTC)
        cutoff = _iso_us_at(now - IDEMPOTENCY_TTL)

        def work() -> None:
            self._conn.execute(
                "DELETE FROM idempotency_keys WHERE created_at < ?", (cutoff,)
            )
            self._conn.execute(
                "INSERT OR REPLACE INTO idempotency_keys "
                "(owner_key, idem_key, fingerprint, response, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (owner_key, key, fingerprint, response, _iso_us_at(now)),
            )

        self._run_tx(work)

    def document_ids(self) -> list[UUID]:
        rows = self._conn.execute("SELECT doc_id FROM documents ORDER BY doc_id")
        return [UUID(r["doc_id"]) for r in rows.fetchall()]

    def document_groups(self, doc_id: UUID) -> tuple[str, ...]:
        row = self._conn.execute(
            "SELECT group_ids FROM documents WHERE doc_id = ?", (str(doc_id),)
        ).fetchone()
        return () if row is None else tuple(json.loads(row["group_ids"]))

    def set_document_groups(self, doc_id: UUID, group_ids: list[str]) -> bool:
        if not group_ids:
            raise ValueError("a document needs at least one group (D-142)")
        found = False

        def work() -> None:
            nonlocal found
            cur = self._conn.execute(
                "UPDATE documents SET group_ids = ? WHERE doc_id = ?",
                (_groups_json(group_ids), str(doc_id)),
            )
            found = cur.rowcount == 1

        self._run_tx(work)
        return found

    def document_metadata(self, doc_id: UUID) -> dict[str, str]:
        row = self._conn.execute(
            "SELECT metadata FROM documents WHERE doc_id = ?", (str(doc_id),)
        ).fetchone()
        return {} if row is None else dict(json.loads(row["metadata"]))

    def set_document_metadata(self, doc_id: UUID, metadata: Mapping[str, str]) -> bool:
        found = False

        def work() -> None:
            nonlocal found
            cur = self._conn.execute(
                "UPDATE documents SET metadata = ? WHERE doc_id = ?",
                (json.dumps(dict(metadata), sort_keys=True), str(doc_id)),
            )
            found = cur.rowcount == 1

        self._run_tx(work)
        return found

    def merge_document_metadata(
        self, doc_id: UUID, extra: Mapping[str, str]
    ) -> dict[str, str]:
        """Additively merge keys into the stored metadata; returns the merged result."""
        merged = {**self.document_metadata(doc_id), **extra}
        self.set_document_metadata(doc_id, merged)
        return merged

    def active_documents_without_group(self) -> list[UUID]:
        """Live documents with no group: candidates for the owner to delete."""
        rows = self._conn.execute(
            "SELECT doc_id FROM documents WHERE deleted_at IS NULL "
            "AND group_ids = '[]' ORDER BY doc_id"
        ).fetchall()
        return [UUID(r["doc_id"]) for r in rows]

    def documents_by_content_hash(self) -> dict[str, list[tuple[UUID, str]]]:
        """content_hash -> [(doc_id, filename)] of live (not trashed) documents."""
        rows = self._conn.execute(
            "SELECT doc_id, filename, content_hash FROM documents "
            "WHERE deleted_at IS NULL ORDER BY doc_id"
        ).fetchall()
        out: dict[str, list[tuple[UUID, str]]] = {}
        for r in rows:
            out.setdefault(str(r["content_hash"]), []).append(
                (UUID(r["doc_id"]), str(r["filename"]))
            )
        return out

    def active_document_by_name(self, filename: str) -> tuple[UUID, str] | None:
        """(doc_id, content_hash) of the newest live document with this file name."""
        row = self._conn.execute(
            "SELECT doc_id, content_hash FROM documents "
            "WHERE filename = ? AND deleted_at IS NULL "
            "ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (filename,),
        ).fetchone()
        return None if row is None else (UUID(row["doc_id"]), str(row["content_hash"]))

    def document_title(self, doc_id: UUID) -> str | None:
        row = self._conn.execute(
            "SELECT title FROM documents WHERE doc_id = ?", (str(doc_id),)
        ).fetchone()
        return None if row is None else str(row["title"])

    def document_filename(self, doc_id: UUID) -> str | None:
        row = self._conn.execute(
            "SELECT filename FROM documents WHERE doc_id = ?", (str(doc_id),)
        ).fetchone()
        return None if row is None else str(row["filename"])

    def update_document_title(self, doc_id: UUID, title: str) -> bool:
        found = False

        def work() -> None:
            nonlocal found
            cur = self._conn.execute(
                "UPDATE documents SET title = ? WHERE doc_id = ?",
                (title, str(doc_id)),
            )
            found = cur.rowcount == 1

        self._run_tx(work)
        return found

    def documents_for_title_backfill(self) -> list[tuple[UUID, str, str, str]]:
        """(doc_id, filename, title, storage_key) of every document."""
        rows = self._conn.execute(
            "SELECT doc_id, filename, title, storage_key FROM documents ORDER BY doc_id"
        ).fetchall()
        return [
            (
                UUID(r["doc_id"]),
                str(r["filename"]),
                str(r["title"]),
                str(r["storage_key"]),
            )
            for r in rows
        ]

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
    return Document(
        doc_id=UUID(row["doc_id"]),
        filename=str(row["filename"]),
        title=str(row["title"]),
        content_hash=str(row["content_hash"]),
        owner_id=str(row["owner_id"]),
        group_ids=list(json.loads(row["group_ids"])),
        storage_key=str(row["storage_key"]),
        created_at=_parse_iso(str(row["created_at"])),
        updated_at=_parse_iso(str(row["updated_at"])),
        deleted_at=deleted_at,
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
