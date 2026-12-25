"""Minimal fake ingest + search HTTP server for bench tests (OpenAPI-shaped)."""

from __future__ import annotations

import json
import re
import threading
import unicodedata
import uuid
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, cast
from urllib.parse import urlparse

from .models import Evidence, GoldenCase, ManifestEntry
from .validate import PageCache


def _normalize_query(query: str) -> str:
    folded = unicodedata.normalize("NFKD", query.casefold().replace("ł", "l"))
    ascii_text = "".join(c for c in folded if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", ascii_text)).strip()


_CHITCHAT = frozenset({"czesc", "hej", "dzien dobry"})


def _fake_query_class(query: str) -> str:
    """Minimal rules aligned with backend ``rule_class`` for bench tests."""
    raw = query.strip()
    if raw in {"???", "...", "?"}:
        return "clarify"
    normalized = _normalize_query(query)
    if not normalized:
        return "clarify"
    if normalized in _CHITCHAT:
        return "refuse"
    return "retrieve"


@dataclass
class FakeSearchHit:
    """Preconfigured search response per query substring."""

    query_contains: str
    doc_uuid: str
    evidence: Evidence
    ranks: dict[str, int] = field(default_factory=lambda: {"bm25": 1, "knn": 2, "rrf": 1})
    decision_p_yes: float | None = None
    rerank_rank: int | None = None


@dataclass
class FakeStackState:
    manifest_by_file: dict[str, ManifestEntry]
    uuid_by_manifest: dict[str, str] = field(default_factory=dict)
    jobs: dict[str, dict[str, Any]] = field(default_factory=dict)
    search_hits: list[FakeSearchHit] = field(default_factory=list)
    pages: PageCache | None = None
    required_api_key: str | None = None
    seen_api_keys: list[str | None] = field(default_factory=list)


def _uuid_for(state: FakeStackState, manifest_id: str) -> str:
    if manifest_id not in state.uuid_by_manifest:
        state.uuid_by_manifest[manifest_id] = str(uuid.uuid5(uuid.NAMESPACE_URL, manifest_id))
    return state.uuid_by_manifest[manifest_id]


class FakeStack:
    def __init__(self, state: FakeStackState) -> None:
        self.state = state
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.base_url = ""

    def start(self) -> str:
        handler = _make_handler(self.state)
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        addr = self._server.server_address
        if addr is None:
            raise RuntimeError("fake server nie nasłuchuje")
        host = addr[0].decode() if isinstance(addr[0], bytes) else str(addr[0])
        port = addr[1]
        self.base_url = f"http://{host}:{port}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self.base_url

    def close(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
        if self._thread:
            self._thread.join(timeout=5)


def _make_handler(state: FakeStackState) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: object) -> None:
            return

        def _json(self, code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self) -> bool:
            key = (self.headers.get("Authorization") or "").removeprefix("Bearer ") or None
            state.seen_api_keys.append(key)
            if state.required_api_key is not None and key != state.required_api_key:
                self._json(401, {"error": "invalid_api_key", "detail": "invalid_api_key"})
                return False
            return True

        def do_POST(self) -> None:
            if not self._authorized():
                return
            path = urlparse(self.path).path
            if path == "/v1/documents":
                self._upload()
            elif path == "/v1/search":
                self._search()
            else:
                self._json(404, {"error": "not_found"})

        def do_GET(self) -> None:
            if not self._authorized():
                return
            path = urlparse(self.path).path
            if path.startswith("/v1/jobs/"):
                job_id = path.removeprefix("/v1/jobs/").strip("/")
                job = state.jobs.get(job_id)
                if not job:
                    self._json(404, {"error": "not_found", "detail": job_id})
                    return
                self._json(200, job)
                return
            self._json(404, {"error": "not_found"})

        def _upload(self) -> None:
            import cgi

            env = {"REQUEST_METHOD": "POST", "CONTENT_TYPE": self.headers.get("Content-Type", "")}
            form = cgi.FieldStorage(fp=cast(Any, self.rfile), headers=self.headers, environ=env)
            batch_id = str(uuid.uuid4())
            items: list[dict[str, Any]] = []
            files = form["files[]"] if "files[]" in form else []  # noqa: SIM401
            if not isinstance(files, list):
                files = [files]
            for upload in files:
                filename = upload.filename or "upload.pdf"
                manifest = state.manifest_by_file.get(filename)
                if manifest is None:
                    basename = filename.split("/")[-1]
                    for entry in state.manifest_by_file.values():
                        if entry.file.endswith(basename):
                            manifest = entry
                            break
                if manifest is None:
                    items.append(
                        {
                            "filename": filename,
                            "status": "rejected",
                            "error": {"error": "invalid_pdf", "detail": "unknown file"},
                        }
                    )
                    continue
                doc_id = _uuid_for(state, manifest.id)
                job_id = str(uuid.uuid4())
                state.jobs[job_id] = {
                    "job_id": job_id,
                    "batch_id": batch_id,
                    "doc_id": doc_id,
                    "status": "completed",
                    "chunks_count": 1,
                    "error_code": None,
                    "created_at": "2026-11-29T00:00:00Z",
                    "updated_at": "2026-11-29T00:00:00Z",
                }
                items.append(
                    {
                        "filename": filename,
                        "status": "queued",
                        "doc_id": doc_id,
                        "job_id": job_id,
                    }
                )
            self._json(202, {"batch_id": batch_id, "items": items})

        def _search(self) -> None:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length) if length else b"{}"
            req = json.loads(raw)
            query = str(req.get("query", ""))
            query_class = _fake_query_class(query)
            if query_class in ("refuse", "clarify"):
                self._json(
                    200,
                    {
                        "trace_id": str(uuid.uuid4()),
                        "query_class": query_class,
                        "abstain": True,
                        "message": "bench gate",
                        "degraded": [],
                        "results": [],
                        "timings_ms": {"router": 0.5, "total": 0.5},
                    },
                )
                return
            hit = next((h for h in state.search_hits if h.query_contains in query), None)
            if hit is None:
                self._json(
                    200,
                    {
                        "trace_id": str(uuid.uuid4()),
                        "query_class": query_class,
                        "abstain": False,
                        "degraded": [],
                        "results": [],
                        "timings_ms": {"total": 1},
                    },
                )
                return
            text = hit.evidence.quote
            if state.pages is not None:
                page_text = state.pages(hit.evidence.doc, hit.evidence.page)
                if page_text:
                    text = page_text
            stages: dict[str, object] = {
                stage: {"rank": rank, "score": 0.5} for stage, rank in hit.ranks.items()
            }
            if hit.decision_p_yes is not None:
                stages["gemini_decisions"] = {"p_yes": hit.decision_p_yes}
            if hit.rerank_rank is not None:
                stages["rerank"] = {"rank": hit.rerank_rank, "score": 0.91}
            frag = {
                "rank": 1,
                "chunk_id": "chk-test",
                "doc_id": hit.doc_uuid,
                "title": hit.evidence.doc,
                "page": hit.evidence.page,
                "text": text,
                "score": 0.9,
                "source": {"label": "test"},
                "stages": stages,
            }
            timings: dict[str, float] = {"bm25_knn": 2, "rrf": 1, "total": 3}
            if hit.decision_p_yes is not None:
                timings["gemini_decisions"] = 10.0
            self._json(
                200,
                {
                    "trace_id": str(uuid.uuid4()),
                    "query_class": query_class,
                    "abstain": False,
                    "degraded": [],
                    "results": [frag],
                    "timings_ms": timings,
                },
            )

    return Handler


def stack_from_corpus(
    manifest: list[ManifestEntry],
    pages: PageCache,
    cases: list[GoldenCase],
) -> FakeStack:
    by_file = {entry.file.split("/")[-1]: entry for entry in manifest}
    by_file.update({entry.file: entry for entry in manifest})
    state = FakeStackState(manifest_by_file=by_file, pages=pages)
    for entry in manifest:
        _uuid_for(state, entry.id)
    hits: list[FakeSearchHit] = []
    for case in cases:
        if case.must_abstain or not case.expected_evidence:
            continue
        ev = case.expected_evidence[0]
        hits.append(
            FakeSearchHit(
                query_contains=case.query[:48],
                doc_uuid=_uuid_for(state, ev.doc),
                evidence=ev,
            )
        )
    state.search_hits = hits
    return FakeStack(state)
