# ruff: noqa: E501
"""D-148: sesja „Analizuj i reindeksuj” — maszyna stanów, dialog, plan, job, przegląd, publikacja, rollback.

Zasady egzekwowane tu (nie w UI): brak publikacji bez zatwierdzonego planu i bez przeglądu, twardy limit
kosztu sesji, weryfikator z innego modelu niż generator, wersja domyślna nietykalna (warstwa ukryta
do publikacji, rollback = przełączenie widoczności).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from collections.abc import Coroutine
from typing import Any
from uuid import UUID, uuid4, uuid5

from ragger.analyze_reindex import prompts, verify
from ragger.analyze_reindex.estimate import estimate_cost
from ragger.analyze_reindex.llm import JsonLLM, LLMError
from ragger.analyze_reindex.store import ACTIVE_STATES, AnalyzeStore
from ragger.analyze_reindex.trace import SessionTracer
from ragger.app_state import AppState
from ragger.config import Settings
from ragger.contracts.chunks import Chunk
from ragger.contracts.index import IndexingError
from ragger.doc_metadata import VALUE_RE

_LOG = logging.getLogger(__name__)
_NS = UUID("6f1d1c0e-8a53-4b0a-9c1e-5d7d3a4a2f10")
OP_TYPES = {
    "clean_noise",
    "dedupe",
    "assign_metadata",
    "normalize_product_names",
    "resolve_versions",
    "exclude_document",
    "split_tables",
    "table_rows_to_sentences",
    "add_context",
    "build_notes",
}
DETERMINISTIC_OPS = {"clean_noise", "dedupe", "exclude_document"}
BATCH_CHARS = 9000
_FILLER = re.compile(r"-{3,}|[ \t]{3,}")


class SessionError(Exception):
    def __init__(self, status: int, code: str, detail: str | None = None) -> None:
        super().__init__(code)
        self.status, self.code, self.detail = status, code, detail


class CostLimitReached(Exception):
    pass


def _slug(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    v = re.sub(r"[^a-z0-9_.-]+", "-", value.strip().lower()).strip("-")[:64]
    return v if VALUE_RE.match(v) else None


def _clean_text(text: str) -> str:
    return _FILLER.sub(
        lambda m: "-" if m.group().startswith("-") else "  ", text
    ).strip()


class SessionCancelled(Exception):
    """Sesja anulowana w trakcie pracy — przerywamy bez kolejnych wywołań."""


class AnalyzeReindexService:
    def __init__(
        self,
        *,
        store: AnalyzeStore,
        state: AppState,
        llm: JsonLLM,
        tracer: SessionTracer,
        settings: Settings,
    ) -> None:
        self.store, self.state, self.llm, self.tracer, self.settings = (
            store,
            state,
            llm,
            tracer,
            settings,
        )
        self._last_llm_exc: LLMError | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._by_sid: dict[str, set[asyncio.Task[None]]] = {}

    def _track(self, sid: str, coro: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(coro)
        for reg in (self._tasks, self._by_sid.setdefault(sid, set())):
            reg.add(task)

        def done(t: asyncio.Task[None]) -> None:
            self._tasks.discard(t)
            group = self._by_sid.get(sid)
            if group is not None:
                group.discard(t)
                if not group:
                    self._by_sid.pop(sid, None)

        task.add_done_callback(done)

    def _ensure_live(self, sid: str) -> None:
        """Po anulowaniu (lub porażce) sesji nie wolno wołać LLM ani pisać do indeksu."""
        sess = self.store.get_session(sid)
        if sess is None or sess["state"] in ("cancelled", "failed"):
            raise SessionCancelled

    # ------------------------------------------------------------------ infra
    @property
    def _index(self) -> Any:
        return self.state.indexer

    def _require_index(self) -> None:
        if not hasattr(self._index, "index_analysis_chunks"):
            raise SessionError(503, "index_unavailable")
        if getattr(self._index, "ready", True) is False:
            raise SessionError(503, "index_unavailable")

    def _spawn(self, sid: str, coro: Coroutine[Any, Any, None]) -> None:
        self._track(sid, self._guard(sid, coro))

    async def wait_idle(self) -> None:
        while self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)

    async def _guard(self, sid: str, coro: Coroutine[Any, Any, None]) -> None:
        try:
            await coro
        except (SessionCancelled, asyncio.CancelledError):
            pass
        except CostLimitReached:
            await self._fail(
                sid, "cost_limit_reached", "Wyczerpano limit kosztu sesji."
            )
        except LLMError as exc:
            _LOG.warning(
                "analyze_reindex_llm_failed_session stage=%s model=%s %s",
                getattr(exc, "stage", "?"),
                getattr(exc, "model", "?"),
                exc.summary(),
            )
            await self._fail(
                sid,
                "llm_unavailable",
                f"Dostawca modelu jest niedostępny. ({_llm_detail(exc)})",
            )
        except IndexingError:
            await self._fail(sid, "index_unavailable", "Indeks jest niedostępny.")
        except Exception:
            _LOG.exception("analyze_reindex_session_failed")
            await self._fail(sid, "internal_error", "Nieoczekiwany błąd sesji.")
        finally:
            await self._cleanup_if_dead(sid)

    async def _cleanup_if_dead(self, sid: str) -> None:
        """Zadanie skończone z dowolnego powodu: sesja anulowana/nieudana nie zostawia warstwy w indeksie."""
        sess = self.store.get_session(sid)
        if sess is not None and sess["state"] in ("cancelled", "failed"):
            await asyncio.shield(self._drop_points(sid))

    async def _fail(self, sid: str, code: str, message: str) -> None:
        sess = self.store.get_session(sid)
        if sess is None or sess["state"] not in ACTIVE_STATES:
            return
        self.store.set_state(sid, "failed", failure_code=code, failure_message=message)
        await self._drop_points(sid)

    async def _drop_points(self, sid: str) -> None:
        try:
            await self._index.delete_analysis(sid)
        except Exception:  # noqa: BLE001
            _LOG.warning("analyze_reindex_cleanup_failed")

    async def recover(self) -> None:
        """Po restarcie: sesje w stanach przejściowych nie mają już zadania (D-153).

        `running` z wygenerowanymi pozycjami trafia do `review` z ostrzeżeniem; pozostałe
        (także `running` bez pozycji) kończą jako `failed` z kodem `interrupted`.
        """
        for s in self.store.sessions_in_states(("analyzing", "planning", "running")):
            sid = s["session_id"]
            if s["state"] == "running" and self.store.item_counts(sid)["total"]:
                # Zrobiona (i opłacona) praca nie przepada: właściciel decyduje o tym, co jest.
                prog = dict(s["progress"] or {})
                prog.setdefault("warnings", []).append(
                    "Sesja przerwana restartem serwera — część dokumentów mogła nie "
                    "zostać przetworzona."
                )
                if self.store.set_state(
                    sid, "review", expect=("running",), progress=prog
                ):
                    continue
            await self._fail(
                s["session_id"], "interrupted", "Sesja przerwana restartem serwera."
            )
        for s in self.store.sessions_in_states(("review",)):
            self.store.reset_regenerating(s["session_id"])

    async def _call(
        self,
        sid: str,
        step: str,
        *,
        model: str,
        system: str,
        payload: dict[str, Any],
        max_tokens: int = 4000,
        generation: bool = True,
    ) -> dict[str, Any]:
        self._ensure_live(sid)
        sess = self.store.get_session(sid)
        assert sess is not None
        if sess["spent_usd"] >= sess["max_cost_usd"]:
            raise CostLimitReached
        started = time.time_ns()
        user = json.dumps(payload, ensure_ascii=False)
        try:
            result = await self.llm.complete_json(
                model=model, system=system, user=user, max_tokens=max_tokens
            )
        except LLMError as exc:
            exc.stage, exc.model = step.split(":")[0], model  # type: ignore[attr-defined]
            raise
        self.store.add_cost(sid, result.cost_usd)
        await self.tracer.step(
            sid,
            sess["group_id"],
            step,
            generation=generation,
            model=model,
            input=payload,
            output=result.data,
            cost_usd=result.cost_usd,
            usage=result.usage,
            started_ns=started,
        )
        return result.data

    # -------------------------------------------------------------- widoki
    def view(self, sess: dict[str, Any]) -> dict[str, Any]:
        sid = sess["session_id"]
        counts = self.store.item_counts(sid)
        failure = (
            {"code": sess["failure_code"], "message": sess["failure_message"] or ""}
            if sess["failure_code"]
            else None
        )
        return {
            "session_id": sid,
            "group_id": sess["group_id"],
            "scope": "document" if sess["doc_id"] else "group",
            "doc_id": sess["doc_id"],
            "state": sess["state"],
            "failure": failure,
            "cost": {
                "spent_usd": round(sess["spent_usd"], 6),
                "limit_usd": sess["max_cost_usd"],
            },
            "model": sess["model"],
            "verifier_model": sess["verifier_model"],
            "documents_total": len(sess["documents"]),
            "report": sess["report"],
            "plan": self.store.current_plan(sid),
            "progress": sess["progress"],
            "item_counts": counts if counts["total"] else None,
            "published_at": sess["published_at"],
            "rolled_back_at": sess["rolled_back_at"],
            "created_by": sess["created_by"],
            "created_at": sess["created_at"],
            "updated_at": sess["updated_at"],
        }

    @staticmethod
    def item_view(item: dict[str, Any]) -> dict[str, Any]:
        keys = (
            "item_id",
            "kind",
            "title",
            "text",
            "original_text",
            "product",
            "doc_type",
            "source",
            "verification",
            "status",
            "revision",
            "edited",
            "comments",
            "updated_at",
        )
        return {k: item[k] for k in keys}

    # ----------------------------------------------------------- start sesji
    async def create(
        self,
        *,
        group_id: str,
        created_by: str,
        max_cost_usd: float,
        model: str | None,
        verifier_model: str | None,
        doc_id: str | None = None,
    ) -> dict[str, Any]:
        st = self.settings
        if max_cost_usd > st.analyze_reindex_max_cost_usd:
            raise SessionError(422, "max_cost_above_server_limit")
        model = model or st.analyze_reindex_model
        verifier = verifier_model or st.analyze_reindex_verifier_model
        if model == verifier:
            raise SessionError(422, "verifier_must_differ_from_generator")
        self._require_index()
        if doc_id is not None:  # zakres dokumentu: ten sam model, jeden dokument
            info = self.store.document_info(doc_id)
            if info is None or group_id not in info["group_ids"]:
                raise SessionError(404, "document_not_found")
            docs = [info]
        else:
            docs = self.store.group_documents(group_id)
        if not docs:
            raise SessionError(422, "group_empty")
        sid = self.store.create_session(
            group_id=group_id,
            created_by=created_by,
            doc_id=doc_id,
            max_cost_usd=max_cost_usd,
            model=model,
            verifier_model=verifier,
            documents=[
                {
                    "doc_id": d["doc_id"],
                    "title": d["title"],
                    "content_hash": d["content_hash"],
                }
                for d in docs
            ],
        )
        if sid is None:
            raise SessionError(409, "session_active")
        self._spawn(sid, self._analyze(sid))
        sess = self.store.get_session(sid)
        assert sess is not None
        return self.view(sess)

    async def _default_chunks(self, doc_id: str) -> list[Chunk]:
        lister = getattr(self._index, "list_chunks_for_document", None)
        if lister is None:
            return []
        return list(await lister(UUID(doc_id), layer="default"))

    # -------------------------------------------------------------- analiza
    async def _analyze(self, sid: str) -> None:
        sess = self.store.get_session(sid)
        assert sess is not None
        many = len(sess["documents"]) > 30
        digest = []
        pages = 0
        for d in sess["documents"]:
            chunks = await self._default_chunks(d["doc_id"])
            pages += max((c.page or 0 for c in chunks), default=0)
            digest.append(
                {
                    "doc_id": d["doc_id"],
                    "title": d["title"],
                    "chunks": len(chunks),
                    "tables": sum(1 for c in chunks if c.kind == "table"),
                    "chars": sum(len(c.text) for c in chunks),
                    "samples_untrusted": [
                        c.text[:200] for c in chunks[: 1 if many else 3]
                    ],
                }
            )
        data = await self._call(
            sid,
            "analysis",
            model=sess["model"],
            system=prompts.ANALYZE,
            payload={"documents": digest},
            max_tokens=6000,
        )
        report = self._report(data.get("report"), sess, pages)
        self.store.add_message(
            sid,
            "assistant",
            str(data.get("message") or "Przejrzałem dokumenty grupy."),
            questions=self._questions(data.get("questions")),
            proposals=self._proposals(data.get("proposals")),
        )
        self.store.set_state(
            sid, "awaiting_answers", expect=("analyzing",), report=report
        )

    @staticmethod
    def _report(raw: object, sess: dict[str, Any], pages: int) -> dict[str, Any]:
        r = raw if isinstance(raw, dict) else {}
        ids = {d["doc_id"] for d in sess["documents"]}
        products = [
            {
                "name": str(p["name"]),
                "doc_ids": [i for i in p.get("doc_ids", []) if i in ids],
            }
            for p in r.get("products", [])
            if isinstance(p, dict) and p.get("name")
        ]
        findings = [
            {
                "kind": f.get("kind")
                if f.get("kind")
                in {"versions", "duplicates", "noise", "tables", "products", "other"}
                else "other",
                "summary": str(f.get("summary", "")),
                "doc_ids": [i for i in f.get("doc_ids", []) if i in ids],
            }
            for f in r.get("findings", [])
            if isinstance(f, dict)
        ]
        noise = r.get("noise_share")
        return {
            "documents": len(sess["documents"]),
            "pages": pages,
            "products": products,
            "tables": int(r.get("tables") or 0),
            "duplicates": int(r.get("duplicates") or 0),
            "noise_share": min(1.0, max(0.0, float(noise)))
            if isinstance(noise, (int, float))
            else 0.0,
            "findings": findings,
        }

    @staticmethod
    def _questions(raw: object) -> list[dict[str, Any]]:
        out = []
        for q in raw if isinstance(raw, list) else []:
            if not isinstance(q, dict) or not q.get("text"):
                continue
            kind = (
                q.get("kind")
                if q.get("kind")
                in {"single_choice", "multi_choice", "yes_no", "free_text"}
                else "free_text"
            )
            options = [str(o) for o in q.get("options") or []]
            suggested = q.get("suggested") if q.get("suggested") in options else None
            out.append(
                {
                    "question_id": str(q.get("question_id") or f"q{uuid4().hex[:8]}"),
                    "text": str(q["text"]),
                    "why": q.get("why"),
                    "kind": kind,
                    "options": options,
                    "suggested": suggested,
                    "doc_ids": [str(x) for x in q.get("doc_ids") or []],
                }
            )
        return out

    @staticmethod
    def _proposals(raw: object) -> list[dict[str, Any]]:
        out = []
        for p in raw if isinstance(raw, list) else []:
            if not isinstance(p, dict) or not p.get("label"):
                continue
            answers = [
                {"question_id": str(a["question_id"]), "value": a["value"]}
                for a in p.get("answers") or []
                if isinstance(a, dict)
                and "question_id" in a
                and isinstance(a.get("value"), (str, bool, list))
            ]
            out.append(
                {
                    "proposal_id": str(p.get("proposal_id") or f"p{uuid4().hex[:8]}"),
                    "label": str(p["label"]),
                    "content": p.get("content"),
                    "answers": answers,
                    "request_plan": bool(p.get("request_plan")),
                    "recommended": bool(p.get("recommended")),
                }
            )
        return out

    # --------------------------------------------------------------- dialog
    def post_message(
        self,
        sid: str,
        *,
        by: str,
        content: str | None,
        answers: list[dict[str, Any]],
        request_plan: bool,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        sess = self._get(sid)
        if sess["state"] not in ("awaiting_answers", "awaiting_plan_approval"):
            raise SessionError(409, "invalid_state")
        if not (content and content.strip()) and not answers:
            raise SessionError(
                422, "invalid_request", "Wymagane `content` albo `answers`."
            )
        known = {
            q["question_id"]
            for m in self.store.list_messages(sid)
            for q in m["questions"]
        }
        if any(a["question_id"] not in known for a in answers):
            raise SessionError(422, "unknown_question_id")
        if sess["spent_usd"] >= sess["max_cost_usd"]:
            raise SessionError(402, "cost_limit_reached")
        planning = request_plan or sess["state"] == "awaiting_plan_approval"
        target = "planning" if planning else "analyzing"
        if not self.store.set_state(sid, target, expect=(sess["state"],)):
            raise SessionError(409, "invalid_state")
        msg = self.store.add_message(
            sid,
            "user",
            (content or "").strip(),
            answers=answers,
            request_plan=request_plan,
        )
        self._spawn(sid, self._plan(sid) if planning else self._turn(sid))
        return self.view(self._get(sid)), msg

    def _history(self, sid: str) -> list[dict[str, Any]]:
        return [
            {
                "role": m["role"],
                "content_untrusted": m["content"],
                "questions": m["questions"],
                "answers_untrusted": m["answers"],
            }
            for m in self.store.list_messages(sid)
        ]

    def _decisions(self, sid: str, plan: dict[str, Any]) -> dict[str, Any]:
        """Dla generatora: tylko wypowiedzi i odpowiedzi człowieka oraz założenia planu — bez czatu o procesie."""
        said = [
            {
                "content_untrusted": m["content"],
                "answers_untrusted": m["answers"],
            }
            for m in self.store.list_messages(sid)
            if m["role"] == "user"
        ]
        return {
            "user_messages": said,
            "accepted_assumptions": plan["estimate"].get("assumptions", []),
        }

    async def _turn(self, sid: str) -> None:
        sess = self._get(sid)
        data = await self._call(
            sid,
            "dialog_turn",
            model=sess["model"],
            system=prompts.TURN,
            payload={"report": sess["report"], "history": self._history(sid)},
        )
        self.store.add_message(
            sid,
            "assistant",
            str(data.get("message") or "Rozumiem."),
            questions=self._questions(data.get("questions")),
            proposals=self._proposals(data.get("proposals")),
        )
        self.store.set_state(sid, "awaiting_answers", expect=("analyzing",))

    # ----------------------------------------------------------------- plan
    async def _plan(self, sid: str) -> None:
        sess = self._get(sid)
        prev = self.store.current_plan(sid)
        doc_ids = {d["doc_id"] for d in sess["documents"]}
        data = await self._call(
            sid,
            "plan",
            model=sess["model"],
            system=prompts.PLAN,
            max_tokens=5000,
            payload={
                "report": sess["report"],
                "history": self._history(sid),
                "previous_plan": prev,
                "documents": [
                    {"doc_id": d["doc_id"], "title": d["title"]}
                    for d in sess["documents"]
                ],
            },
        )
        ops = []
        for i, o in enumerate(data.get("operations") or []):
            if not isinstance(o, dict) or o.get("type") not in OP_TYPES:
                continue
            ops.append(
                {
                    "op_id": str(o.get("op_id") or f"op{i + 1}"),
                    "type": o["type"],
                    "description": str(o.get("description") or o["type"]),
                    "doc_ids": [d for d in o.get("doc_ids") or [] if d in doc_ids],
                    "params": o.get("params")
                    if isinstance(o.get("params"), dict)
                    else {},
                    "uses_llm": o["type"] not in DETERMINISTIC_OPS,
                }
            )
        excluded = {
            d for o in ops if o["type"] == "exclude_document" for d in o["doc_ids"]
        }
        chars = items = 0
        for d in sess["documents"]:
            if d["doc_id"] in excluded:
                continue
            chunks = await self._default_chunks(d["doc_id"])
            chars += sum(len(c.text) for c in chunks)
            items += len(chunks)
        est: dict[str, Any] = estimate_cost(
            chars=chars,
            items=items,
            model=sess["model"],
            verifier_model=sess["verifier_model"],
            uses_llm=any(o["uses_llm"] for o in ops),
        )
        est.update(
            items=items,
            documents=len(sess["documents"]) - len(excluded),
            assumptions=[str(a) for a in data.get("assumptions") or []],
        )
        plan = self.store.add_plan(sid, str(data.get("summary") or ""), ops, est)
        self.store.add_message(
            sid,
            "assistant",
            f"Przygotowałem plan (wersja {plan['version']}): {plan['summary']} "
            + (
                "Przyjąłem: "
                + "; ".join(est["assumptions"])
                + ". Zatwierdzenie planu oznacza akceptację tych założeń. "
                if est["assumptions"]
                else ""
            )
            + ""
            f"Szacunek kosztu: {est['cost_usd_min']}–{est['cost_usd_max']} USD. Sprawdź go i zatwierdź albo napisz, co zmienić.",
        )
        self.store.set_state(sid, "awaiting_plan_approval", expect=("planning",))

    def approve(
        self, sid: str, *, by: str, plan_id: str, confirm_cost_usd: float
    ) -> dict[str, Any]:
        sess = self._get(sid)
        if sess["state"] != "awaiting_plan_approval":
            raise SessionError(409, "invalid_state")
        plan = self.store.current_plan(sid)
        if plan is None or plan["plan_id"] != plan_id or plan["status"] != "draft":
            raise SessionError(409, "plan_superseded")
        top = float(plan["estimate"]["cost_usd_max"])
        if confirm_cost_usd < top:
            raise SessionError(422, "cost_not_confirmed")
        if top > sess["max_cost_usd"] - sess["spent_usd"]:
            raise SessionError(422, "estimate_exceeds_limit")
        if not self.store.set_state(
            sid,
            "running",
            expect=("awaiting_plan_approval",),
            progress={
                "documents_done": 0,
                "documents_total": plan["estimate"]["documents"],
                "items_done": 0,
                "items_total": None,
                "current_doc_id": None,
                "warnings": [],
            },
        ):
            raise SessionError(409, "invalid_state")
        self.store.approve_plan(plan_id, by)
        self._spawn(sid, self._run(sid))
        return self.view(self._get(sid))

    # ------------------------------------------------------------------ job
    async def _run(self, sid: str) -> None:
        sess = self._get(sid)
        plan = self.store.current_plan(sid)
        assert plan is not None and plan["status"] == "approved"
        excluded = {
            d
            for o in plan["operations"]
            if o["type"] == "exclude_document"
            for d in o["doc_ids"]
        }
        docs = [d for d in sess["documents"] if d["doc_id"] not in excluded]
        use_llm = any(o["uses_llm"] for o in plan["operations"])
        progress = dict(sess["progress"] or {})
        progress.update(
            documents_total=len(docs), warnings=[], excluded_docs=sorted(excluded)
        )
        history = self._decisions(sid, plan)
        seq = 0
        for done, d in enumerate(docs):
            if (self._get(sid))["state"] != "running":
                await self._drop_points(sid)
                return
            progress["current_doc_id"] = d["doc_id"]
            self.store.update_session(sid, progress=progress)
            if self.store.document_hash(d["doc_id"]) != d["content_hash"]:
                progress["warnings"].append(
                    f"Dokument {d['title']} zmienił się po starcie sesji — pominięty."
                )
            else:
                seq = await self._process_doc(
                    sess, plan, history, d, use_llm, seq, progress
                )
            progress.update(documents_done=done + 1, items_done=seq)
            self.store.update_session(sid, progress=progress)
        progress["current_doc_id"] = None
        progress["items_total"] = seq
        if seq == 0 and progress.get("llm_failed_batches"):
            raise self._last_llm_exc or LLMError(
                "llm_unavailable", kind="all_batches_failed"
            )
        if progress["warnings"]:  # pominięcia widać też w raporcie sesji
            self.store.update_session(
                sid,
                report={**(sess["report"] or {}), "run_warnings": progress["warnings"]},
            )
        if not self.store.set_state(
            sid, "review", expect=("running",), progress=progress
        ):
            await self._drop_points(sid)

    def _batch_failed(
        self, progress: dict[str, Any], d: dict[str, str], n: int, exc: LLMError
    ) -> None:
        """Błąd jednej partii nie zabija sesji: partia idzie do ostrzeżeń, reszta leci dalej.

        Błąd trwały (klucz/limit/model) albo 3 porażki z rzędu przerywają sesję.
        """
        self._last_llm_exc = exc
        progress["llm_failed_batches"] = progress.get("llm_failed_batches", 0) + 1
        progress["llm_streak"] = progress.get("llm_streak", 0) + 1
        progress["warnings"].append(
            f"Dokument {d['title']}: partia {n} fragm. nie została wygenerowana "
            f"({exc.summary()})."
        )
        if exc.status in FATAL_LLM_STATUS or progress["llm_streak"] >= 3:
            raise exc

    async def _process_doc(
        self,
        sess: dict[str, Any],
        plan: dict[str, Any],
        history: dict[str, Any],
        d: dict[str, str],
        use_llm: bool,
        seq: int,
        progress: dict[str, Any],
    ) -> int:
        sid = sess["session_id"]
        chunks = await self._default_chunks(d["doc_id"])
        if not chunks:
            progress["warnings"].append(
                f"Dokument {d['title']} nie ma fragmentów — pominięty."
            )
            return seq
        by_id = {str(c.chunk_id): c for c in chunks}
        seen: set[str] = set()
        prepared: list[Chunk] = []
        dropped: list[str] = []
        for ch in chunks:  # deterministycznie, bez LLM: duplikaty dokładne
            key = verify.collapse(ch.text)
            if key in seen:
                dropped.append(str(ch.chunk_id))
                continue
            seen.add(key)
            prepared.append(ch)
        if dropped:
            self._emit(
                sid,
                "source_dropped",
                None,
                actor="system",
                source_chunk_ids=dropped,
                reason="duplicate",
            )
        base = chunks[0]
        covered: set[str] = set()

        async def flush(raw_items: list[dict[str, Any]]) -> None:
            nonlocal seq
            built = self._build_items(
                sid, d, by_id, chunks, raw_items, progress["warnings"]
            )
            covered.update(str(c.chunk_id) for b in built for c in b["src"])
            await self._judge(sess, built)
            seq = await self._store_items(
                sess, d, built, seq, base
            )  # na żywo, partiami
            progress["items_done"] = seq
            self.store.update_session(sid, progress=progress)

        if use_llm:
            batch: list[Chunk] = []
            size = 0
            for c in [*prepared, None]:  # None = ostatnia partia
                if c is not None and (not batch or size + len(c.text) <= BATCH_CHARS):
                    batch.append(c)
                    size += len(c.text)
                    continue
                if batch:
                    try:
                        data = await self._call(
                            sid,
                            f"generate:{d['doc_id']}",
                            model=sess["model"],
                            system=prompts.GENERATE,
                            max_tokens=8000,
                            payload={
                                "plan": {
                                    "summary": plan["summary"],
                                    "operations": plan["operations"],
                                },
                                "decisions": history,
                                "chunks_untrusted": [
                                    {
                                        "chunk_id": str(x.chunk_id),
                                        "page": x.page,
                                        "kind": x.kind,
                                        "text": _clean_text(x.text),
                                    }
                                    for x in batch
                                ],
                            },
                        )
                    except LLMError as exc:
                        self._batch_failed(progress, d, len(batch), exc)
                    else:
                        progress["llm_streak"] = 0
                        await flush(
                            [i for i in data.get("items") or [] if isinstance(i, dict)]
                        )
                batch, size = ([c], len(c.text)) if c is not None else ([], 0)
        else:
            await flush(
                [
                    {
                        "kind": "chunk",
                        "text": _clean_text(c.text),
                        "chunk_ids": [str(c.chunk_id)],
                        "quotes": [],
                    }
                    for c in prepared
                ]
            )
        missed = [str(c.chunk_id) for c in prepared if str(c.chunk_id) not in covered]
        if use_llm and missed:  # pokrycie: fragmenty bez żadnej pozycji są raportowane
            progress["warnings"].append(
                f"Dokument {d['title']}: {len(missed)} z {len(prepared)} fragmentów "
                "nie ma pozycji w przeglądzie (pominięte przez generator)."
            )
            progress.setdefault("uncovered_chunk_ids", {})[d["doc_id"]] = missed
        return seq

    def _build_items(
        self,
        sid: str,
        d: dict[str, str],
        by_id: dict[str, Chunk],
        chunks: list[Chunk],
        raw_items: list[dict[str, Any]],
        warnings: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        warnings = warnings if warnings is not None else []
        pages = {
            p
            for c in chunks
            for p in range(c.page or 0, (c.page_end or c.page or 0) + 1)
            if c.page
        }
        built = []
        for raw in raw_items:
            text = str(raw.get("text") or "").strip()
            if not text:
                continue
            ids = [
                i for i in (str(x) for x in raw.get("chunk_ids") or []) if i in by_id
            ]
            quotes = [str(q) for q in raw.get("quotes") or []]
            if (
                not ids
            ):  # generator nie wskazał fragmentu: spróbuj go odzyskać z cytatów/treści
                ids = verify.recover_chunk_ids(text, quotes, chunks)
            src = [by_id[i] for i in ids]
            source_text = "\n".join(c.text for c in src)
            if not src or verify.is_process_note(text, source_text):
                warnings.append(
                    "Pominięto pozycję bez odniesienia do treści źródła"
                    f" (dokument {d['title']}): {text[:60]}"
                )
                continue
            page = src[0].page if src else None
            checks = verify.check_item(
                text=text,
                quotes=quotes,
                source_text=source_text,
                page=page,
                source_pages=pages,
                chunks_known=bool(src),
            )
            kind = (
                raw.get("kind")
                if raw.get("kind") in {"note", "chunk", "table_row_sentence"}
                else "note"
            )
            built.append(
                {
                    "item_id": uuid4().hex,
                    "kind": kind,
                    "title": str(raw.get("title") or "").strip()
                    or verify.derive_title(text),
                    "text": text,
                    "product": _slug(raw.get("product")),
                    "doc_type": _slug(raw.get("doc_type")),
                    "doc_id": d["doc_id"],
                    "page": page,
                    "src": src,
                    "source_text": source_text,
                    "checks": checks,
                    "source": {
                        "doc_id": d["doc_id"],
                        "doc_title": d["title"],
                        "page": page or 0,
                        "source_url": f"/v1/documents/{d['doc_id']}"
                        + (f"#page={page}" if page else ""),
                        "quotes": quotes,
                        "original_chunk_ids": ids,
                        "chunk_id": ids[0] if ids else None,
                        "original_chunks": [
                            {
                                "chunk_id": str(c.chunk_id),
                                "page": c.page,
                                "page_end": c.page_end or c.page,
                            }
                            for c in src
                        ],
                        "page_end": max(
                            (c.page_end or c.page or 0 for c in src), default=0
                        )
                        or None,
                        "is_new": not src,
                        "original_text": source_text[:20000] or None,
                        "original_text_truncated": len(source_text) > 20000,
                    },
                }
            )
        return built

    async def _judge(self, sess: dict[str, Any], built: list[dict[str, Any]]) -> None:
        """Sędzia (inny model) tylko dla treści nowej; fragment przepisany dosłownie nie wymaga LLM."""
        need = [
            b
            for b in built
            if b["source_text"]
            and verify.collapse(b["text"]) != verify.collapse(b["source_text"])
        ]
        verdicts: dict[str, str] = {}
        for start in range(0, len(need), 12):
            part = need[start : start + 12]
            try:
                data = await self._call(
                    sess["session_id"],
                    "verify",
                    model=sess["verifier_model"],
                    system=prompts.JUDGE,
                    max_tokens=6000,  # modele „myślące” zjadają budżet na rozumowanie
                    payload={
                        "items": [
                            {
                                "item_id": b["item_id"],
                                "text_untrusted": b["text"],
                                "source_untrusted": b["source_text"][:6000],
                            }
                            for b in part
                        ]
                    },
                )
            except LLMError as exc:
                if exc.status in FATAL_LLM_STATUS:
                    raise
                # Brak werdyktu = „partial” (nie ufamy) — praca generatora nie przepada.
                _LOG.warning("analyze_reindex_verify_skipped %s", exc.summary())
                continue
            for v in data.get("verdicts") or []:
                if isinstance(v, dict) and v.get("verdict") in (
                    "supported",
                    "partial",
                    "unsupported",
                ):
                    verdicts[str(v.get("item_id"))] = v["verdict"]
        for b in built:
            if b in need:
                verdict = verdicts.get(
                    b["item_id"], "partial"
                )  # brak werdyktu = nie ufamy
                model = sess["verifier_model"]
            else:
                verdict, model = None, None
            b["verification"] = verify.build_verification(
                [*b["checks"], verify.judge_check(verdict, model)], verdict, model
            )

    def _chunk_for_item(self, b: dict[str, Any], doc_title: str, sid: str) -> Chunk:
        base: Chunk = b["src"][0] if b["src"] else b["base"]
        return Chunk(
            chunk_id=uuid5(_NS, f"{sid}:{b['item_id']}:{b.get('revision', 1)}"),
            doc_id=UUID(b["doc_id"]),
            title=base.title,
            page=b["page"],
            page_end=None,
            section=None,
            path=base.title,
            kind="table"
            if b["src"] and all(c.kind == "table" for c in b["src"])
            else "text",
            text=b["text"],
            content_hash=hashlib.sha256(b["text"].encode()).hexdigest(),
            owner_id=base.owner_id,
            group_ids=base.group_ids,
        )

    async def _store_items(
        self,
        sess: dict[str, Any],
        d: dict[str, str],
        built: list[dict[str, Any]],
        seq: int,
        base_chunk: Chunk,
    ) -> int:
        sid = sess["session_id"]
        if not built:
            return seq
        chunks, meta = [], {}
        for b in built:
            b.setdefault("base", base_chunk)
            chunk = self._chunk_for_item(b, d["title"], sid)
            b["chunk"] = chunk
            chunks.append(chunk)
            meta[chunk.chunk_id] = {k: b[k] for k in ("product", "doc_type") if b[k]}
        self._ensure_live(sid)
        await self._index.index_analysis_chunks(chunks, analysis_id=sid, metadata=meta)
        self._ensure_live(sid)
        for b in built:
            seq += 1
            self.store.add_item(sid, seq, {**b, "chunk_id": str(b["chunk"].chunk_id)})
            self._emit(sid, "item_added", b["item_id"], actor="assistant")
        return seq

    # ------------------------------------------------------------- przegląd
    _RESTORABLE = (
        "text",
        "title",
        "original_text",
        "product",
        "doc_type",
        "source",
        "verification",
        "status",
        "edited",
    )

    def _snapshot(self, item: dict[str, Any]) -> dict[str, Any]:
        return {k: item[k] for k in self._RESTORABLE}

    def _emit(
        self,
        sid: str,
        type_: str,
        item_id: str | None,
        *,
        actor: str,
        before: dict[str, Any] | None = None,
        undo: bool = False,
        source_chunk_ids: list[str] | None = None,
        reason: str | None = None,
    ) -> None:
        """Zdarzenie strumienia zmian (SSE `change`, id = seq); `before` umożliwia cofnięcie."""
        item = self.store.get_item(sid, item_id) if item_id else None
        self.store.add_change(
            sid,
            type_,
            item_id,
            item["revision"] if item else None,
            actor,
            {
                "item": self.item_view(item) if item else None,
                "source_chunk_ids": source_chunk_ids or [],
                "reason": reason,
            },
            before=before,
            undo=undo,
        )

    async def undo(self, sid: str, item_id: str, *, by: str) -> dict[str, Any]:
        sess = self._get(sid)
        if sess["state"] != "review":
            raise SessionError(409, "invalid_state")
        item = self.store.get_item(sid, item_id)
        if item is None:
            raise SessionError(404, "item_not_found")
        if item["status"] == "regenerating":
            raise SessionError(409, "item_regenerating")
        change = self.store.undoable_change(sid, item_id)
        if change is None:
            raise SessionError(409, "nothing_to_undo")
        b = change["before"]
        rev = item["revision"] + 1
        fields: dict[str, Any] = {k: b[k] for k in self._RESTORABLE}
        fields["revision"] = rev
        fields["flagged"] = int(b["verification"]["status"] == "flagged")
        if b["text"] != item["text"]:
            fields["chunk_id"] = await self._reindex(
                sess, item, b["text"], rev, b["product"], b["doc_type"]
            )
        self.store.update_item(sid, item_id, **fields)
        self.store.mark_undone(change["seq"])
        self._emit(sid, "item_updated", item_id, actor="user", undo=True)
        return self.item_view(self.store.get_item(sid, item_id))  # type: ignore[arg-type]

    def _get(self, sid: str) -> dict[str, Any]:
        sess = self.store.get_session(sid)
        if sess is None:
            raise SessionError(404, "session_not_found")
        return sess

    async def patch_item(
        self,
        sid: str,
        item_id: str,
        *,
        by: str,
        status: str | None,
        text: str | None,
        comment: str | None,
        base_revision: int | None = None,
    ) -> tuple[int, dict[str, Any]]:
        sess = self._get(sid)
        if sess["state"] != "review":
            raise SessionError(409, "invalid_state")
        item = self.store.get_item(sid, item_id)
        if item is None:
            raise SessionError(404, "item_not_found")
        if item["status"] == "regenerating":
            raise SessionError(409, "item_regenerating")
        if text is not None and base_revision is None:
            raise SessionError(422, "base_revision_required")
        if base_revision is not None and base_revision != item["revision"]:
            raise SessionError(
                409, "revision_conflict", f"current_revision={item['revision']}"
            )
        given = [x for x in (status, text, comment) if x is not None]
        if not given:
            raise SessionError(422, "invalid_request")
        if comment is not None and len(given) > 1:
            raise SessionError(422, "conflicting_fields")
        if status is not None and status not in ("accepted", "rejected", "pending"):
            raise SessionError(422, "invalid_request")
        if text is not None and not text.strip():
            raise SessionError(422, "invalid_request")
        if comment is not None:
            if sess["spent_usd"] >= sess["max_cost_usd"]:
                raise SessionError(402, "cost_limit_reached")
            comments = [
                *item["comments"],
                {"comment": comment, "created_by": by, "created_at": _now()},
            ]
            before = self._snapshot(item)
            self.store.update_item(
                sid, item_id, status="regenerating", comments=comments
            )
            self._emit(sid, "item_status", item_id, actor="user")
            self._spawn_item(sid, self._regenerate(sid, item_id, comment, before))
            return 202, self.item_view(self.store.get_item(sid, item_id))  # type: ignore[arg-type]
        fields: dict[str, Any] = {}
        if text is not None:
            fields.update(await self._edited(sess, item, text.strip()))
        if status is not None:
            fields["status"] = status
        self.store.update_item(sid, item_id, **fields)
        self._emit(
            sid,
            "item_updated" if text is not None else "item_status",
            item_id,
            actor="user",
            before=self._snapshot(item),
        )
        return 200, self.item_view(self.store.get_item(sid, item_id))  # type: ignore[arg-type]

    def bulk_status(
        self,
        sid: str,
        item_ids: list[str],
        *,
        status: str,
        include_flagged: bool = False,
        base_revisions: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        """Zbiorcza akceptacja/odrzucenie: pomija pozycje, których nie wolno nadpisać (z powodem)."""
        sess = self._get(sid)
        if sess["state"] != "review":
            raise SessionError(409, "invalid_state")
        if status not in ("accepted", "rejected"):
            raise SessionError(422, "invalid_request")
        ok: list[str] = []
        skipped: list[dict[str, str]] = []
        revs = base_revisions or {}
        for item_id in dict.fromkeys(item_ids):
            item = self.store.get_item(sid, item_id)
            reason = None
            if item is None:
                reason = "item_not_found"
            elif item["status"] == "regenerating":
                reason = "regenerating"
            elif revs.get(item_id, item["revision"]) != item["revision"]:
                reason = "revision_conflict"
            elif item["edited"]:
                reason = "edited_manually"
            elif item["status"] == "rejected" and status == "accepted":
                reason = "previously_rejected"
            elif item["status"] == status:
                reason = "already_set"
            elif item["verification"]["status"] == "flagged" and not include_flagged:
                reason = "flagged"
            if reason:
                skipped.append({"item_id": item_id, "reason": reason})
            else:
                ok.append(item_id)
        if ok:
            self.store.bulk_set_status(
                sid, ok, status, actor="user", view=self.item_view
            )
        return {"updated": ok, "skipped": skipped}

    def _spawn_item(self, sid: str, coro: Coroutine[Any, Any, None]) -> None:
        async def run() -> None:
            try:
                await coro
            except (SessionCancelled, asyncio.CancelledError):
                pass
            except Exception:  # noqa: BLE001 - błąd regeneracji nie psuje sesji
                _LOG.warning("analyze_reindex_regenerate_failed")
            finally:
                await self._cleanup_if_dead(sid)

        self._track(sid, run())

    async def _source_for(self, item: dict[str, Any]) -> tuple[str, set[int], bool]:
        chunks = await self._default_chunks(item["doc_id"])
        ids = set(item["source"]["original_chunk_ids"])
        src = [c for c in chunks if str(c.chunk_id) in ids]
        pages = {
            p
            for c in chunks
            if c.page
            for p in range(c.page, (c.page_end or c.page) + 1)
        }
        return "\n".join(c.text for c in src), pages, bool(src)

    async def _reindex(
        self,
        sess: dict[str, Any],
        item: dict[str, Any],
        text: str,
        revision: int,
        product: Any,
        doc_type: Any,
    ) -> str:
        chunks = await self._default_chunks(item["doc_id"])
        ids = set(item["source"]["original_chunk_ids"])
        src = [c for c in chunks if str(c.chunk_id) in ids]
        b = {
            "item_id": item["item_id"],
            "doc_id": item["doc_id"],
            "text": text,
            "page": item["page"],
            "src": src,
            "base": chunks[0],
            "revision": revision,
        }
        chunk = self._chunk_for_item(b, "", sess["session_id"])
        await self._index.index_analysis_chunks(
            [chunk],
            analysis_id=sess["session_id"],
            metadata={
                chunk.chunk_id: {
                    k: v for k, v in (("product", product), ("doc_type", doc_type)) if v
                }
            },
        )
        old = UUID(item["chunk_id"])
        if old != chunk.chunk_id:
            await self._index.delete_chunks([old])
        return str(chunk.chunk_id)

    async def _edited(
        self, sess: dict[str, Any], item: dict[str, Any], text: str
    ) -> dict[str, Any]:
        source_text, pages, known = await self._source_for(item)
        checks = verify.check_item(
            text=text,
            quotes=item["source"]["quotes"],
            source_text=source_text,
            page=item["page"],
            source_pages=pages,
            chunks_known=known,
        )
        judge = next(
            (c for c in item["verification"]["checks"] if c["check"] == "judge"),
            verify.judge_check(None, None),
        )
        stale = verify.with_stale_judge(
            {**item["verification"], "checks": [*checks, judge]}
        )
        stale = verify.recompute_status(stale)
        rev = item["revision"] + 1
        chunk_id = await self._reindex(
            sess, item, text, rev, item["product"], item["doc_type"]
        )
        await self.tracer.step(
            sess["session_id"],
            sess["group_id"],
            "manual_edit",
            input={"item_id": item["item_id"]},
            output=stale["status"],
        )
        return {
            "text": text,
            "original_text": item["original_text"] or item["text"],
            "edited": 1,
            "revision": rev,
            "verification": stale,
            "flagged": int(stale["status"] == "flagged"),
            "chunk_id": chunk_id,
        }

    async def _regenerate(
        self, sid: str, item_id: str, comment: str, before: dict[str, Any]
    ) -> None:
        sess = self._get(sid)
        item = self.store.get_item(sid, item_id)
        assert item is not None
        try:
            source_text, pages, known = await self._source_for(item)
            data = await self._call(
                sid,
                "regenerate",
                model=sess["model"],
                system=prompts.REGENERATE,
                payload={
                    "item_text": item["text"],
                    "comment_untrusted": comment,
                    "source_untrusted": source_text[:8000],
                },
            )
            text = str(data.get("text") or "").strip()
            if not text:
                raise LLMError("empty")
            quotes = [str(q) for q in data.get("quotes") or []]
            checks = verify.check_item(
                text=text,
                quotes=quotes,
                source_text=source_text,
                page=item["page"],
                source_pages=pages,
                chunks_known=known,
            )
            verdicts = await self._call(
                sid,
                "verify",
                model=sess["verifier_model"],
                system=prompts.JUDGE,
                max_tokens=1000,
                payload={
                    "items": [
                        {
                            "item_id": item_id,
                            "text_untrusted": text,
                            "source_untrusted": source_text[:6000],
                        }
                    ]
                },
            )
            verdict = next(
                (
                    v.get("verdict")
                    for v in verdicts.get("verdicts") or []
                    if isinstance(v, dict)
                    and v.get("verdict") in ("supported", "partial", "unsupported")
                ),
                "partial",
            )
            ver = verify.build_verification(
                [*checks, verify.judge_check(verdict, sess["verifier_model"])],
                verdict,
                sess["verifier_model"],
            )
            product = _slug(data.get("product")) or item["product"]
            doc_type = _slug(data.get("doc_type")) or item["doc_type"]
            rev = item["revision"] + 1
            self._ensure_live(sid)
            chunk_id = await self._reindex(sess, item, text, rev, product, doc_type)
            self._ensure_live(sid)
            self.store.update_item(
                sid,
                item_id,
                text=text,
                title=data.get("title") or item["title"],
                product=product,
                doc_type=doc_type,
                verification=ver,
                flagged=int(ver["status"] == "flagged"),
                revision=rev,
                status="pending",
                original_text=item["original_text"] or item["text"],
                chunk_id=chunk_id,
                source={**item["source"], "quotes": quotes or item["source"]["quotes"]},
            )
            self._emit(sid, "item_updated", item_id, actor="assistant", before=before)
        except Exception:
            self.store.update_item(sid, item_id, status="pending")
            self._emit(
                sid,
                "item_status",
                item_id,
                actor="system",
                reason="regeneration_failed",
            )
            raise

    # ---------------------------------------------------- publikacja, rollback
    async def publish(self, sid: str, *, by: str) -> dict[str, Any]:
        sess = self._get(sid)
        if sess["state"] != "review":
            raise SessionError(409, "invalid_state")
        counts = self.store.item_counts(sid)
        if counts["regenerating"]:
            raise SessionError(409, "items_regenerating")
        if counts["flagged_unresolved"]:
            raise SessionError(409, "flagged_items_unresolved")
        self._require_index()
        items = self.store.all_items(sid)
        stale = {
            d["doc_id"]
            for d in sess["documents"]
            if self.store.document_hash(d["doc_id"]) != d["content_hash"]
        }
        live = [
            i for i in items if i["status"] != "rejected" and i["doc_id"] not in stale
        ]
        dead = [i for i in items if i["status"] == "rejected" or i["doc_id"] in stale]
        covered = sorted({i["doc_id"] for i in live})
        excluded = [
            d
            for d in (sess["progress"] or {}).get("excluded_docs", [])
            if d not in stale
        ]
        keep_visible = {
            c
            for i in items
            if i["status"] == "rejected"
            for c in i["source"]["original_chunk_ids"]
        }
        if sess["doc_id"] is not None:
            for g in self.store.published_sessions(sess["group_id"]):
                prog = g["progress"] or {}
                covers = sess["doc_id"] in (
                    *prog.get("covered_docs", []),
                    *prog.get("excluded_docs", []),
                )
                if g["doc_id"] is None and covers:
                    raise SessionError(409, "group_session_published")
        for previous in self.store.published_sessions(sess["group_id"], sess["doc_id"]):
            if previous["session_id"] != sid:
                await self._revert(previous)
        # D-154: zastępujemy tylko fragmenty będące źródłem publikowanej pozycji (i ich
        # dokładne duplikaty); fragmenty bez pozycji zostają widoczne bez zmian.
        hide: list[UUID] = []
        for doc_id in covered:
            chunks = await self._default_chunks(doc_id)
            used = {
                c
                for i in live
                if i["doc_id"] == doc_id
                for c in i["source"]["original_chunk_ids"]
            }
            texts = {verify.collapse(c.text) for c in chunks if str(c.chunk_id) in used}
            hide += [
                c.chunk_id
                for c in chunks
                if str(c.chunk_id) not in keep_visible
                and verify.collapse(c.text) in texts
            ]
        for doc_id in excluded:  # wykluczenie z planu: cały dokument
            hide += [c.chunk_id for c in await self._default_chunks(doc_id)]
        shown = [UUID(i["chunk_id"]) for i in live]
        try:
            await self._index.set_chunks_hidden(shown, hidden=False)
            await self._index.set_chunks_hidden(hide, hidden=True)
        except Exception:
            try:
                await self._index.set_chunks_hidden(shown, hidden=True)
                await self._index.set_chunks_hidden(hide, hidden=False)
            except Exception:  # noqa: BLE001
                _LOG.warning("analyze_reindex_publish_undo_failed")
            raise SessionError(503, "index_unavailable") from None
        await self._index.delete_chunks([UUID(i["chunk_id"]) for i in dead])
        progress = {
            **(sess["progress"] or {}),
            "covered_docs": covered,
            "excluded_docs": excluded,
        }
        self.store.set_state(
            sid, "published", expect=("review",), progress=progress, published_at=_now()
        )
        await self.tracer.step(
            sid,
            sess["group_id"],
            "publish",
            input={"by": by},
            output={"documents": len(covered), "items": len(live)},
        )
        return self.view(self._get(sid))

    async def _revert(self, sess: dict[str, Any]) -> None:
        """Przywraca wersję domyślną grupy względem danej sesji (bez LLM)."""
        prog = sess["progress"] or {}
        docs = [*prog.get("covered_docs", []), *prog.get("excluded_docs", [])]
        defaults: list[UUID] = []
        for doc_id in docs:
            defaults += [c.chunk_id for c in await self._default_chunks(doc_id)]
        mine = [
            UUID(i["chunk_id"])
            for i in self.store.all_items(sess["session_id"])
            if i["status"] != "rejected"
        ]
        try:
            await self._index.set_chunks_hidden(defaults, hidden=False)
            await self._index.set_chunks_hidden(mine, hidden=True)
        except Exception:
            raise SessionError(503, "index_unavailable") from None
        self.store.set_state(
            sess["session_id"],
            "rolled_back",
            expect=("published",),
            rolled_back_at=_now(),
        )

    async def rollback(self, sid: str, *, by: str) -> dict[str, Any]:
        sess = self._get(sid)
        if sess["state"] != "published":
            raise SessionError(409, "invalid_state")
        await self._revert(sess)
        await self.tracer.step(
            sid, sess["group_id"], "rollback", input={"by": by}, output="default"
        )
        return self.view(self._get(sid))

    async def cancel(self, sid: str) -> dict[str, Any]:
        sess = self._get(sid)
        if sess["state"] == "published":
            raise SessionError(409, "session_published")
        if not self.store.set_state(sid, "cancelled", expect=ACTIVE_STATES):
            raise SessionError(409, "invalid_state")
        tasks = list(self._by_sid.get(sid, ()))
        for t in tasks:
            t.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        await self._drop_points(sid)
        return self.view(self._get(sid))

    async def cancel_document_sessions(self, doc_id: str) -> int:
        """Usunięcie dokumentu: anuluj jego aktywne sesje (zadania + ukryta warstwa)."""
        n = 0
        for sid in self.store.active_doc_sessions(doc_id):
            try:
                await self.cancel(sid)
                n += 1
            except SessionError:  # sesja zmieniła stan równolegle
                continue
        return n


def _llm_detail(exc: LLMError) -> str:
    """Przyczyna do `failure_message`: etap, model, rodzaj błędu — bez kluczy i nagłówków."""
    return (
        f"etap={getattr(exc, 'stage', '?')}, model={getattr(exc, 'model', '?')}, "
        f"{exc.summary().replace(' ', ', ')}"
    )


FATAL_LLM_STATUS = (
    401,
    402,
    403,
    404,
)  # klucz/limit/nazwa modelu: dalsze próby nie mają sensu


def _now() -> str:
    from ragger.db.store import _iso, utc_now

    return _iso(utc_now())
