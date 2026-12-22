"""RG-admin-log-stream: structured backend logs in a ring buffer (and JSONL file).

Entries come from the `ragger` and `uvicorn` loggers only, carry the correlation ids
of the request that produced them and never hold credentials.
"""

from __future__ import annotations

import json
import logging
import time
from collections import deque
from collections.abc import Callable
from contextvars import ContextVar
from datetime import UTC, datetime
from itertools import count
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any
from uuid import uuid4

from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ragger.logging_safety import redact_content
from ragger.request_context import client_id

BUFFER_SIZE = 5000
FILE_MAX_BYTES = 10_000_000
FILE_BACKUPS = 5
_MAX_TEXT = 2000
# Record attributes (`extra=`) copied into an entry; anything else stays out.
_EXTRA: tuple[str, ...] = (
    "method",
    "route",
    "status",
    "duration_ms",
    "trace_id",
    "stages",
    "degraded",
    "results",
    "query",
)
_CONTEXT = ("request_id", "conversation_id", "app_name", "route")
# The log endpoints and liveness probes would only log themselves.
_QUIET = ("/v1/admin/logs", "/health")

_context: ContextVar[dict[str, str] | None] = ContextVar("log_context", default=None)
_request_log = logging.getLogger("ragger.request")


def set_log_context(**values: str | None) -> None:
    """Add ids learned later (application, conversation) to the current request."""
    context = _context.get()
    if context is not None:
        context.update({key: value for key, value in values.items() if value})


class LogBuffer(logging.Handler):
    def __init__(self, secrets: list[str], size: int = BUFFER_SIZE) -> None:
        super().__init__(logging.INFO)
        self._secrets = secrets
        self._entries: deque[dict[str, Any]] = deque(maxlen=size)
        # Time-based start: ids keep growing across restarts, so resume works.
        self._seq = count(int(time.time() * 1000))
        self.file: RotatingFileHandler | None = None

    def emit(self, record: logging.LogRecord) -> None:
        try:
            entry = self._entry(record)
            with self.lock:  # type: ignore[union-attr]
                entry["seq"] = next(self._seq)
                self._entries.append(entry)
            if self.file is not None:
                line = json.dumps(entry, ensure_ascii=False, default=str)
                self.file.handle(logging.makeLogRecord({"msg": line}))
        except Exception:
            self.handleError(record)

    def _entry(self, record: logging.LogRecord) -> dict[str, Any]:
        def clean(text: str) -> str:
            return redact_content(text, self._secrets)[:_MAX_TEXT]

        entry: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": clean(record.getMessage()),
        }
        context = _context.get() or {}
        entry.update({key: context[key] for key in _CONTEXT if key in context})
        for key in _EXTRA:
            value = getattr(record, key, None)
            if value is not None:
                entry[key] = clean(value) if isinstance(value, str) else value
        if record.exc_info or record.exc_text:
            trace = record.exc_text or logging.Formatter().formatException(
                record.exc_info  # type: ignore[arg-type]
            )
            entry["exception"] = clean(trace[-_MAX_TEXT:])
        return entry

    def snapshot(self) -> list[dict[str, Any]]:
        with self.lock:  # type: ignore[union-attr]
            return list(self._entries)


def install_log_buffer(
    secrets: list[str], *, file: Path | None = None
) -> tuple[LogBuffer, Callable[[], None]]:
    """Attach the buffer; returns it and a function that undoes the installation."""
    buffer = LogBuffer(secrets)
    if file is not None:
        file.parent.mkdir(parents=True, exist_ok=True)
        buffer.file = RotatingFileHandler(
            file, maxBytes=FILE_MAX_BYTES, backupCount=FILE_BACKUPS, encoding="utf-8"
        )
    ragger = logging.getLogger("ragger")
    attached: list[tuple[logging.Logger, logging.Handler]] = [
        (ragger, buffer),
        (logging.getLogger("uvicorn"), buffer),
    ]
    if not logging.getLogger().handlers:
        # Any handler here silences Python's last-resort stderr output; keep it.
        console = logging.StreamHandler()
        console.setLevel(logging.WARNING)
        attached.append((ragger, console))
    previous_level = ragger.level
    ragger.setLevel(logging.INFO)
    for logger, handler in attached:
        logger.addHandler(handler)

    def uninstall() -> None:
        for logger, handler in attached:
            logger.removeHandler(handler)
        ragger.setLevel(previous_level)
        if buffer.file is not None:
            buffer.file.close()

    return buffer, uninstall


class RequestLogMiddleware:
    """Correlation ids for every request and one completion entry per request.

    Plain ASGI, so the context also covers streamed responses."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        request_id = client_id(request, "X-Request-Id") or uuid4().hex
        request.state.request_id = request_id
        context = {"request_id": request_id, "route": scope["path"]}
        conversation = client_id(request, "X-Conversation-Id")
        if conversation:
            context["conversation_id"] = conversation
        token = _context.set(context)
        started = time.perf_counter()
        status = 500

        async def tagged(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [
                    *message.get("headers", []),
                    (b"x-request-id", request_id.encode()),
                ]
            await send(message)

        try:
            await self.app(scope, receive, tagged)
        finally:
            route = getattr(scope.get("route"), "path", None)
            if route:
                context["route"] = route
            if not scope["path"].startswith(_QUIET):
                _request_log.info(
                    "request",
                    extra={
                        "method": scope["method"],
                        "status": status,
                        "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                    },
                )
            _context.reset(token)
