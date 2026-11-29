"""Local candidate review view: accept / edit / reject, persisted to candidates.yaml (D-109).

Binds to 127.0.0.1 only. Mutating requests must be JSON (forces a CORS preflight that this
server never approves) and, when the browser sends an Origin, it must be this server.
"""

from __future__ import annotations

import datetime as dt
import json
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import yaml
from pydantic import ValidationError

from .models import Candidate, GoldenCase, ManifestEntry, Review
from .store import dump_yaml, file_lock, load_candidates, save_candidates
from .validate import PageLookup, check_case, format_pydantic

HOST = "127.0.0.1"
DEFAULT_PORT = 8767  # 8765/8766 are used by scripts/roadmap_server.py
MAX_BODY = 64 * 1024
TARGET = (80, 100)


class ReviewError(ValueError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


class ReviewApp:
    def __init__(
        self,
        candidates_path: Path,
        refs: dict[str, ManifestEntry],
        pages: PageLookup,
        now: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.UTC),
    ) -> None:
        self.path = candidates_path
        self.refs = refs
        self.pages = pages
        self.now = now
        self.lock = threading.Lock()
        self.candidates = load_candidates(candidates_path)

    def reload(self) -> None:
        """Pick up candidates appended by a concurrent ``generate`` run."""
        with self.lock, file_lock(self.path):
            self.candidates = load_candidates(self.path)

    def state(self) -> dict[str, Any]:
        self.reload()
        counts = {"pending": 0, "accepted": 0, "rejected": 0}
        for c in self.candidates:
            counts[c.review.status] += 1
        return {
            "stats": counts | {"target": list(TARGET)},
            "candidates": [
                c.model_dump(mode="json", exclude_none=True)
                | {"yaml": dump_yaml(c.case.model_dump(mode="json"))}
                for c in self.candidates
            ],
        }

    def page(self, doc: str, page: int) -> str:
        entry = self.refs.get(doc)  # only manifest documents: no arbitrary file reads
        if entry is None:
            raise ReviewError([f"nieznany dokument: {doc}"])
        text = self.pages(entry.id, page)
        if text is None:
            raise ReviewError([f"brak tekstu stron dla {entry.id} (uruchom extract)"])
        return text

    def review(
        self, case_id: str, action: str, note: str = "", edited: str | None = None
    ) -> Candidate:
        if action not in {"accept", "reject", "save", "reset"}:
            raise ReviewError([f"nieznana akcja: {action}"])
        if edited is not None and not isinstance(edited, str):
            raise ReviewError(["pole yaml musi być tekstem"])
        with self.lock, file_lock(self.path):
            candidates = load_candidates(self.path)  # fresh: generate may have appended
            idx = next((i for i, c in enumerate(candidates) if c.case.id == case_id), None)
            if idx is None:
                raise ReviewError([f"nieznany kandydat: {case_id}"])
            current = candidates[idx]
            case = current.case if edited is None else self._parse_edit(edited)
            if case.id != case_id and any(c.case.id == case.id for c in candidates):
                raise ReviewError([f"id {case.id} jest już zajęte"])
            status = {
                "accept": "accepted",
                "reject": "rejected",
                "save": current.review.status,
                "reset": "pending",
            }[action]
            if status == "accepted":  # also when editing an already accepted case
                problems = check_case(case, self.refs, self.pages)
                if problems:
                    raise ReviewError(problems)
            updated = current.model_copy(
                update={
                    "case": case,
                    "review": Review(
                        status=status,  # type: ignore[arg-type]
                        note=" ".join(note.split())[:2000],
                        reviewed_at=self.now() if action != "reset" else None,
                    ),
                }
            )
            candidates[idx] = updated
            save_candidates(self.path, candidates)  # persist first, then publish in memory
            self.candidates = candidates
            return updated

    @staticmethod
    def _parse_edit(text: str) -> GoldenCase:
        try:
            raw = yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise ReviewError([f"niepoprawny YAML: {exc}"]) from None
        try:
            return GoldenCase.model_validate(raw)
        except ValidationError as err:
            raise ReviewError(format_pydantic(err)) from None


def make_handler(app: ReviewApp, port: int) -> type[BaseHTTPRequestHandler]:
    allowed_hosts = {f"{HOST}:{port}", f"localhost:{port}"}
    allowed_origins = {f"http://{h}" for h in allowed_hosts}
    index_html = files("ragger_bench").joinpath("review.html").read_text(encoding="utf-8")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # quiet
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                "style-src 'self' 'unsafe-inline'; connect-src 'self'",
            )
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, data: Any) -> None:
            self._send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json")

        def _host_ok(self) -> bool:
            # DNS rebinding: a foreign site resolving to 127.0.0.1 still sends its own Host.
            if self.headers.get("Host") in allowed_hosts:
                return True
            self._json(421, {"errors": ["niedozwolony Host"]})
            return False

        def do_GET(self) -> None:
            if not self._host_ok():
                return
            url = urlparse(self.path)
            if url.path == "/":
                self._send(200, index_html.encode(), "text/html; charset=utf-8")
            elif url.path == "/api/state":
                self._json(200, app.state())
            elif url.path == "/api/page":
                q = parse_qs(url.query)
                try:
                    text = app.page(q.get("doc", [""])[0], int(q.get("page", ["0"])[0]))
                except (ReviewError, ValueError) as exc:
                    self._json(404, {"errors": [str(exc)]})
                    return
                self._json(200, {"text": text})
            else:
                self._json(404, {"errors": ["not found"]})

        def do_POST(self) -> None:
            if not self._host_ok():
                return
            if urlparse(self.path).path != "/api/review":
                self._json(404, {"errors": ["not found"]})
                return
            origin = self.headers.get("Origin")
            if origin is not None and origin not in allowed_origins:
                self._json(403, {"errors": ["niedozwolone Origin"]})
                return
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                self._json(415, {"errors": ["wymagany application/json"]})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length <= 0 or length > MAX_BODY:
                self._json(413, {"errors": ["niepoprawny rozmiar żądania"]})
                return
            try:
                body = json.loads(self.rfile.read(length))
                updated = app.review(
                    str(body["id"]),
                    str(body["action"]),
                    note=str(body.get("note", "")),
                    edited=body.get("yaml"),
                )
            except ReviewError as exc:
                self._json(400, {"errors": exc.problems})
                return
            except (ValueError, KeyError, TypeError):
                self._json(400, {"errors": ["niepoprawne żądanie"]})
                return
            self._json(200, updated.model_dump(mode="json", exclude_none=True))

    return Handler


def serve(app: ReviewApp, port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((HOST, port), BaseHTTPRequestHandler)
    server.RequestHandlerClass = make_handler(app, server.server_address[1])
    return server
