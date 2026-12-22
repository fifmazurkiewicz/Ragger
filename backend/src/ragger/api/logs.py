"""RG-admin-log-stream: GET /v1/admin/logs and its live SSE variant."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from time import monotonic
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Security
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict

from ragger.api.errors import api_error
from ragger.auth.deps import bearer, require_api_key
from ragger.auth.session import require_admin_session, session_cookie
from ragger.logs import BUFFER_SIZE, LogBuffer

Level = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
_ORDER = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50}
POLL_S = 0.5
HEARTBEAT_S = 15.0
# A stream ends after this long; the client reconnects with Last-Event-ID, which
# re-checks the key (revocation takes effect) and never blocks a restart for long.
STREAM_MAX_S = 300.0

_logs_key = require_api_key("logs")


def require_log_access(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
    cookie: Annotated[str | None, Security(session_cookie)] = None,
) -> None:
    """An API key with the `logs` scope, or an admin session."""
    if credentials is not None:
        _logs_key(request, credentials)
        return
    require_admin_session(request, cookie)


router = APIRouter(
    prefix="/v1/admin/logs",
    tags=["admin"],
    dependencies=[Depends(require_log_access)],
)


class LogEntry(BaseModel):
    model_config = ConfigDict(extra="allow")
    seq: int
    ts: str
    level: str
    logger: str
    msg: str


class LogList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[LogEntry]


@dataclass
class LogFilter:
    level: Level | None = None
    since: datetime | None = None
    request_id: str | None = None
    conversation_id: str | None = None
    q: str | None = None

    def matches(self, entry: dict[str, Any]) -> bool:
        if self.level and _ORDER.get(entry["level"], 0) < _ORDER[self.level]:
            return False
        if self.since and datetime.fromisoformat(entry["ts"]) < self.since:
            return False
        if self.request_id and entry.get("request_id") != self.request_id:
            return False
        if self.conversation_id and (
            entry.get("conversation_id") != self.conversation_id
        ):
            return False
        if self.q:
            return self.q.casefold() in json.dumps(entry, ensure_ascii=False).casefold()
        return True


def log_filter(
    level: Annotated[Level | None, Query()] = None,
    since: Annotated[datetime | None, Query()] = None,
    request_id: Annotated[str | None, Query(max_length=128)] = None,
    conversation_id: Annotated[str | None, Query(max_length=128)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> LogFilter:
    if since is not None and since.tzinfo is None:
        raise api_error(422, "since_needs_timezone")
    return LogFilter(level, since, request_id, conversation_id, q)


FilterDep = Annotated[LogFilter, Depends(log_filter)]


def _buffer(request: Request) -> LogBuffer:
    buffer: LogBuffer | None = getattr(request.app.state, "log_buffer", None)
    if buffer is None:
        raise api_error(503, "logs_unavailable")
    return buffer


@router.get("", operation_id="listLogs", response_model=LogList)
def list_logs(
    request: Request,
    wanted: FilterDep,
    limit: Annotated[int, Query(ge=1, le=BUFFER_SIZE)] = 200,
) -> LogList:
    """Newest `limit` matching entries, oldest first."""
    found = [e for e in _buffer(request).snapshot() if wanted.matches(e)]
    return LogList(items=[LogEntry(**e) for e in found[-limit:]])


@router.get(
    "/stream",
    operation_id="streamLogs",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
def stream_logs(
    request: Request,
    wanted: FilterDep,
    last_event_id: Annotated[str | None, Header()] = None,
) -> StreamingResponse:
    """Live entries; `Last-Event-ID` (or `since`) replays what is still buffered."""
    buffer = _buffer(request)
    newest = buffer.snapshot()
    if last_event_id and last_event_id.isdigit():
        after = int(last_event_id)
    elif wanted.since is not None or not newest:
        after = 0
    else:
        after = newest[-1]["seq"]
    lifetime = getattr(request.app.state, "log_stream_max_s", STREAM_MAX_S)

    async def events() -> AsyncIterator[str]:
        cursor = after
        deadline = monotonic() + lifetime
        beat = monotonic()
        yield ": connected\n\n"
        while True:
            for entry in buffer.snapshot():
                if entry["seq"] <= cursor:
                    continue
                cursor = entry["seq"]
                if wanted.matches(entry):
                    data = json.dumps(entry, ensure_ascii=False, default=str)
                    yield f"id: {cursor}\nevent: log\ndata: {data}\n\n"
                    beat = monotonic()
            if monotonic() >= deadline:
                return
            if monotonic() - beat >= HEARTBEAT_S:
                yield ": keep-alive\n\n"
                beat = monotonic()
            await asyncio.sleep(POLL_S)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
