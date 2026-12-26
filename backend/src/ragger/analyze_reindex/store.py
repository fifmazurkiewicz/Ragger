# ruff: noqa: E501
"""D-148: SQLite sesji „Analizuj i reindeksuj” (kontrakt: docs/api/analyze-reindex.openapi.yaml)."""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

from ragger.db.migrations import migrate
from ragger.db.store import _iso, utc_now

TERMINAL = ("published", "rolled_back", "failed", "cancelled")
# Aktywna = zajmuje grupę (jedna naraz); `published` nie blokuje nowej sesji.
ACTIVE_STATES = (
    "analyzing",
    "awaiting_answers",
    "planning",
    "awaiting_plan_approval",
    "running",
    "review",
)


def _now() -> str:
    return _iso(utc_now())


def _j(value: object) -> str | None:
    return None if value is None else json.dumps(value, ensure_ascii=False)


def _load(value: str | None) -> Any:
    return None if value is None else json.loads(value)


class AnalyzeStore:
    def __init__(self, path: Path) -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            migrate(self._conn)

    def close(self) -> None:
        self._conn.close()

    def _exec(self, sql: str, args: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, args)
            self._conn.commit()
            return cur

    def _all(self, sql: str, args: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, args).fetchall()

    # --- dokumenty grupy -------------------------------------------------
    def group_documents(self, group_id: str) -> list[dict[str, str]]:
        rows = self._all(
            "SELECT DISTINCT d.doc_id, d.title, d.content_hash, d.owner_id FROM documents d, "
            "json_each(d.group_ids) g WHERE g.value = ? AND d.deleted_at IS NULL ORDER BY d.doc_id",
            (group_id,),
        )
        return [dict(r) for r in rows]

    def document_hash(self, doc_id: str) -> str | None:
        rows = self._all(
            "SELECT content_hash FROM documents WHERE doc_id = ? AND deleted_at IS NULL",
            (doc_id,),
        )
        return rows[0]["content_hash"] if rows else None

    # --- sesje -----------------------------------------------------------
    def active_doc_sessions(self, doc_id: str) -> list[str]:
        """Aktywne sesje o zakresie jednego dokumentu (do anulowania przy jego usunięciu)."""
        marks = ",".join("?" * len(ACTIVE_STATES))
        rows = self._all(
            f"SELECT session_id FROM ar_sessions WHERE doc_id=? AND state IN ({marks})",
            (doc_id, *ACTIVE_STATES),
        )
        return [r["session_id"] for r in rows]

    def create_session(
        self,
        *,
        group_id: str,
        created_by: str,
        max_cost_usd: float,
        model: str,
        verifier_model: str,
        documents: list[dict[str, str]],
        doc_id: str | None = None,
    ) -> str | None:
        """None = konflikt z aktywną sesją (atomowo): grupa wyklucza dokumenty i odwrotnie."""
        sid = uuid4().hex
        now = _now()
        with self._lock:
            marks = ",".join("?" * len(ACTIVE_STATES))
            if doc_id is None:  # grupa: wyklucza każdą aktywną sesję w grupie
                busy = self._conn.execute(
                    f"SELECT 1 FROM ar_sessions WHERE group_id=? AND state IN ({marks})",
                    (group_id, *ACTIVE_STATES),
                ).fetchone()
            else:  # dokument: ten sam dokument albo aktywna sesja grupowa
                busy = self._conn.execute(
                    f"SELECT 1 FROM ar_sessions WHERE group_id=? AND state IN ({marks}) "
                    "AND (doc_id IS NULL OR doc_id=?)",
                    (group_id, *ACTIVE_STATES, doc_id),
                ).fetchone()
            if busy:
                return None
            self._conn.execute(
                "INSERT INTO ar_sessions (session_id, group_id, doc_id, state, max_cost_usd, model, "
                "verifier_model, documents, created_by, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    sid,
                    group_id,
                    doc_id,
                    "analyzing",
                    max_cost_usd,
                    model,
                    verifier_model,
                    json.dumps(documents),
                    created_by,
                    now,
                    now,
                ),
            )
            self._conn.commit()
        return sid

    def _session(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        for key in ("documents", "report", "progress"):
            d[key] = _load(d[key])
        return d

    def get_session(self, sid: str) -> dict[str, Any] | None:
        rows = self._all("SELECT * FROM ar_sessions WHERE session_id=?", (sid,))
        return self._session(rows[0]) if rows else None

    def list_sessions(
        self,
        group_id: str,
        state: str | None,
        limit: int,
        offset: int,
        doc_id: str | None = None,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM ar_sessions WHERE group_id=?"
        args: list[Any] = [group_id]
        if doc_id is None:
            sql += " AND doc_id IS NULL"
        else:
            sql += " AND doc_id=?"
            args.append(doc_id)
        if state:
            sql += " AND state=?"
            args.append(state)
        sql += " ORDER BY created_at DESC, session_id LIMIT ? OFFSET ?"
        return [self._session(r) for r in self._all(sql, (*args, limit, offset))]

    def set_state(
        self,
        sid: str,
        state: str,
        *,
        expect: tuple[str, ...] | None = None,
        **fields: Any,
    ) -> bool:
        """Zmiana stanu z opcjonalnym warunkiem (compare-and-set). Zwraca, czy się udało."""
        sets = ["state=?", "updated_at=?"]
        args: list[Any] = [state, _now()]
        for key, value in fields.items():
            sets.append(f"{key}=?")
            args.append(_j(value) if key in ("report", "progress") else value)
        sql = f"UPDATE ar_sessions SET {', '.join(sets)} WHERE session_id=?"
        args.append(sid)
        if expect is not None:
            sql += f" AND state IN ({','.join('?' * len(expect))})"
            args.extend(expect)
        return self._exec(sql, tuple(args)).rowcount == 1

    def update_session(self, sid: str, **fields: Any) -> None:
        sets = ["updated_at=?"]
        args: list[Any] = [_now()]
        for key, value in fields.items():
            sets.append(f"{key}=?")
            args.append(_j(value) if key in ("report", "progress") else value)
        self._exec(
            f"UPDATE ar_sessions SET {', '.join(sets)} WHERE session_id=?", (*args, sid)
        )

    def add_cost(self, sid: str, usd: float) -> float:
        with self._lock:
            self._conn.execute(
                "UPDATE ar_sessions SET spent_usd = spent_usd + ?, updated_at=? WHERE session_id=?",
                (usd, _now(), sid),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT spent_usd FROM ar_sessions WHERE session_id=?", (sid,)
            ).fetchone()
        return float(row["spent_usd"])

    def sessions_in_states(self, states: tuple[str, ...]) -> list[dict[str, Any]]:
        sql = (
            f"SELECT * FROM ar_sessions WHERE state IN ({','.join('?' * len(states))})"
        )
        return [self._session(r) for r in self._all(sql, states)]

    def published_sessions(
        self, group_id: str, doc_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Opublikowane sesje do zastąpienia: dla grupy wszystkie, dla dokumentu — tego dokumentu."""
        sql = "SELECT * FROM ar_sessions WHERE group_id=? AND state='published'"
        args: list[Any] = [group_id]
        if doc_id is not None:
            sql += " AND doc_id=?"
            args.append(doc_id)
        return [self._session(r) for r in self._all(sql, tuple(args))]

    def group_session_published(self, group_id: str) -> bool:
        return bool(
            self._all(
                "SELECT 1 FROM ar_sessions WHERE group_id=? AND state='published' "
                "AND doc_id IS NULL",
                (group_id,),
            )
        )

    def document_info(self, doc_id: str) -> dict[str, Any] | None:
        rows = self._all(
            "SELECT doc_id, title, content_hash, group_ids FROM documents "
            "WHERE doc_id=? AND deleted_at IS NULL",
            (doc_id,),
        )
        if not rows:
            return None
        d = dict(rows[0])
        d["group_ids"] = json.loads(d["group_ids"])
        return d

    # --- zmiany na żywo (SSE, undo) -------------------------------------
    def add_change(
        self,
        sid: str,
        type_: str,
        item_id: str | None,
        revision: int | None,
        actor: str,
        payload: dict[str, Any],
        *,
        before: dict[str, Any] | None = None,
        undo: bool = False,
    ) -> int:
        cur = self._exec(
            "INSERT INTO ar_changes (session_id, type, item_id, revision, actor, undo, "
            "payload, before, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                sid,
                type_,
                item_id,
                revision,
                actor,
                int(undo),
                json.dumps(payload, ensure_ascii=False, default=str),
                _j(before),
                _now(),
            ),
        )
        assert cur.lastrowid is not None
        return int(cur.lastrowid)

    def list_changes(
        self, sid: str, after_seq: int, limit: int = 500
    ) -> list[dict[str, Any]]:
        rows = self._all(
            "SELECT * FROM ar_changes WHERE session_id=? AND seq>? ORDER BY seq LIMIT ?",
            (sid, after_seq, limit),
        )
        out = []
        for r in rows:
            body = _load(r["payload"]) or {}
            out.append(
                {
                    "seq": r["seq"],
                    "type": r["type"],
                    "item_id": r["item_id"],
                    "revision": r["revision"],
                    "actor": r["actor"],
                    "undo": bool(r["undo"]),
                    "item": body.get("item"),
                    "items": body.get("items"),
                    "source_chunk_ids": body.get("source_chunk_ids", []),
                    "reason": body.get("reason"),
                    "created_at": r["created_at"],
                }
            )
        return out

    def last_seq(self, sid: str) -> int:
        row = self._all(
            "SELECT COALESCE(MAX(seq),0) FROM ar_changes WHERE session_id=?", (sid,)
        )
        return int(row[0][0])

    def undoable_change(self, sid: str, item_id: str) -> dict[str, Any] | None:
        rows = self._all(
            "SELECT seq, before FROM ar_changes WHERE session_id=? AND item_id=? "
            "AND before IS NOT NULL AND undone=0 ORDER BY seq DESC LIMIT 1",
            (sid, item_id),
        )
        return (
            {"seq": rows[0]["seq"], "before": _load(rows[0]["before"])}
            if rows
            else None
        )

    def mark_undone(self, seq: int) -> None:
        self._exec("UPDATE ar_changes SET undone=1 WHERE seq=?", (seq,))

    # --- wiadomości ------------------------------------------------------
    def add_message(
        self,
        sid: str,
        role: str,
        content: str,
        *,
        questions: list[Any] | None = None,
        answers: list[Any] | None = None,
        proposals: list[Any] | None = None,
        request_plan: bool = False,
    ) -> dict[str, Any]:
        mid = uuid4().hex
        now = _now()
        with self._lock:
            seq = self._conn.execute(
                "SELECT COALESCE(MAX(seq),0)+1 FROM ar_messages WHERE session_id=?",
                (sid,),
            ).fetchone()[0]
            self._conn.execute(
                "INSERT INTO ar_messages (message_id, session_id, seq, role, content, questions, answers, proposals, "
                "request_plan, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    mid,
                    sid,
                    seq,
                    role,
                    content,
                    _j(questions),
                    _j(answers),
                    _j(proposals),
                    int(request_plan),
                    now,
                ),
            )
            self._conn.commit()
        return {
            "message_id": mid,
            "role": role,
            "content": content,
            "questions": questions or [],
            "answers": answers or [],
            "proposals": proposals or [],
            "request_plan": request_plan,
            "created_at": now,
        }

    def list_messages(self, sid: str) -> list[dict[str, Any]]:
        out = []
        for r in self._all(
            "SELECT * FROM ar_messages WHERE session_id=? ORDER BY seq", (sid,)
        ):
            out.append(
                {
                    "message_id": r["message_id"],
                    "role": r["role"],
                    "content": r["content"],
                    "questions": _load(r["questions"]) or [],
                    "answers": _load(r["answers"]) or [],
                    "proposals": _load(r["proposals"]) or [],
                    "request_plan": bool(r["request_plan"]),
                    "created_at": r["created_at"],
                }
            )
        return out

    # --- plany -----------------------------------------------------------
    def add_plan(
        self, sid: str, summary: str, operations: list[Any], estimate: dict[str, Any]
    ) -> dict[str, Any]:
        pid = uuid4().hex
        now = _now()
        with self._lock:
            self._conn.execute(
                "UPDATE ar_plans SET status='superseded' WHERE session_id=? AND status='draft'",
                (sid,),
            )
            version = self._conn.execute(
                "SELECT COALESCE(MAX(version),0)+1 FROM ar_plans WHERE session_id=?",
                (sid,),
            ).fetchone()[0]
            self._conn.execute(
                "INSERT INTO ar_plans (plan_id, session_id, version, status, summary, operations, estimate, created_at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (
                    pid,
                    sid,
                    version,
                    "draft",
                    summary,
                    json.dumps(operations, ensure_ascii=False),
                    json.dumps(estimate),
                    now,
                ),
            )
            self._conn.commit()
        plan = self.current_plan(sid)
        assert plan is not None
        return plan

    def current_plan(self, sid: str) -> dict[str, Any] | None:
        rows = self._all(
            "SELECT * FROM ar_plans WHERE session_id=? AND status IN ('draft','approved') "
            "ORDER BY version DESC LIMIT 1",
            (sid,),
        )
        if not rows:
            return None
        r = rows[0]
        return {
            "plan_id": r["plan_id"],
            "version": r["version"],
            "status": r["status"],
            "summary": r["summary"],
            "operations": _load(r["operations"]),
            "estimate": _load(r["estimate"]),
            "approved_at": r["approved_at"],
            "approved_by": r["approved_by"],
        }

    def approve_plan(self, plan_id: str, by: str) -> bool:
        return (
            self._exec(
                "UPDATE ar_plans SET status='approved', approved_at=?, approved_by=? "
                "WHERE plan_id=? AND status='draft'",
                (_now(), by, plan_id),
            ).rowcount
            == 1
        )

    # --- pozycje ---------------------------------------------------------
    def add_item(self, sid: str, seq: int, item: dict[str, Any]) -> None:
        self._exec(
            "INSERT INTO ar_items (item_id, session_id, seq, kind, title, text, product, doc_type, doc_id, "
            "page, source, chunk_id, verification, flagged, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                item["item_id"],
                sid,
                seq,
                item["kind"],
                item.get("title"),
                item["text"],
                item.get("product"),
                item.get("doc_type"),
                item["doc_id"],
                item.get("page"),
                json.dumps(item["source"], ensure_ascii=False),
                item["chunk_id"],
                json.dumps(item["verification"], ensure_ascii=False),
                int(item["verification"]["status"] == "flagged"),
                _now(),
            ),
        )

    def _item(self, r: sqlite3.Row) -> dict[str, Any]:
        return {
            "item_id": r["item_id"],
            "kind": r["kind"],
            "title": r["title"],
            "text": r["text"],
            "original_text": r["original_text"],
            "product": r["product"],
            "doc_type": r["doc_type"],
            "doc_id": r["doc_id"],
            "page": r["page"],
            "chunk_id": r["chunk_id"],
            "source": _load(r["source"]),
            "verification": _load(r["verification"]),
            "status": r["status"],
            "revision": r["revision"],
            "edited": bool(r["edited"]),
            "comments": _load(r["comments"]) or [],
            "updated_at": r["updated_at"],
        }

    def get_item(self, sid: str, item_id: str) -> dict[str, Any] | None:
        rows = self._all(
            "SELECT * FROM ar_items WHERE session_id=? AND item_id=?", (sid, item_id)
        )
        return self._item(rows[0]) if rows else None

    def list_items(
        self,
        sid: str,
        *,
        status: str | None = None,
        flagged: bool | None = None,
        product: str | None = None,
        doc_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM ar_items WHERE session_id=?"
        args: list[Any] = [sid]
        for cond, val in (
            ("status=?", status),
            ("product=?", product),
            ("doc_id=?", doc_id),
        ):
            if val is not None:
                sql += f" AND {cond}"
                args.append(val)
        if flagged is not None:
            sql += " AND flagged=?"
            args.append(int(flagged))
        sql += " ORDER BY seq LIMIT ? OFFSET ?"
        return [self._item(r) for r in self._all(sql, (*args, limit, offset))]

    def all_items(self, sid: str) -> list[dict[str, Any]]:
        return [
            self._item(r)
            for r in self._all(
                "SELECT * FROM ar_items WHERE session_id=? ORDER BY seq", (sid,)
            )
        ]

    def count_items(self, sid: str) -> int:
        return int(
            self._all("SELECT COUNT(*) FROM ar_items WHERE session_id=?", (sid,))[0][0]
        )

    def item_counts(self, sid: str) -> dict[str, int]:
        r = self._all(
            "SELECT COUNT(*) total, "
            "SUM(status='pending') pending, SUM(status='accepted') accepted, "
            "SUM(status='rejected') rejected, SUM(status='regenerating') regenerating, "
            "SUM(flagged) flagged, "
            "SUM(flagged AND status NOT IN ('accepted','rejected')) flagged_unresolved "
            "FROM ar_items WHERE session_id=?",
            (sid,),
        )[0]
        return {
            k: int(r[k] or 0)
            for k in (
                "total",
                "pending",
                "accepted",
                "rejected",
                "regenerating",
                "flagged",
                "flagged_unresolved",
            )
        }

    def update_item(self, sid: str, item_id: str, **fields: Any) -> None:
        sets = ["updated_at=?"]
        args: list[Any] = [_now()]
        for key, value in fields.items():
            sets.append(f"{key}=?")
            args.append(
                _j(value) if key in ("source", "verification", "comments") else value
            )
        self._exec(
            f"UPDATE ar_items SET {', '.join(sets)} WHERE session_id=? AND item_id=?",
            (*args, sid, item_id),
        )

    def bulk_set_status(
        self,
        sid: str,
        item_ids: list[str],
        status: str,
        *,
        actor: str,
        view: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> int:
        """Zmiana statusu wielu pozycji + jedno zdarzenie zmian w jednej transakcji."""
        with self._lock:
            try:
                now = _now()
                self._conn.executemany(
                    "UPDATE ar_items SET status=?, updated_at=? WHERE session_id=? AND item_id=?",
                    [(status, now, sid, i) for i in item_ids],
                )
                items = [
                    view(self._item(r))
                    for i in item_ids
                    for r in self._conn.execute(
                        "SELECT * FROM ar_items WHERE session_id=? AND item_id=?",
                        (sid, i),
                    )
                ]
                cur = self._conn.execute(
                    "INSERT INTO ar_changes (session_id, type, item_id, revision, actor, undo, "
                    "payload, before, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        sid,
                        "items_status",
                        None,
                        None,
                        actor,
                        0,
                        json.dumps({"items": items}, ensure_ascii=False, default=str),
                        None,
                        now,
                    ),
                )
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
            assert cur.lastrowid is not None
            return int(cur.lastrowid)

    def reset_regenerating(self, sid: str) -> None:
        self._exec(
            "UPDATE ar_items SET status='pending' WHERE session_id=? AND status='regenerating'",
            (sid,),
        )
