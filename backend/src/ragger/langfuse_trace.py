"""Request-scoped Langfuse ingestion for Search and Answer."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
from pydantic import SecretStr
from starlette.requests import Request

from ragger.config import Settings
from ragger.logging_safety import redact, secret_values
from ragger.spend import add_cost

_LOG = logging.getLogger(__name__)


class LangfuseTracer:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        base_url: str,
        public_key: str,
        secret_key: SecretStr,
        secrets: list[str] | None = None,
    ) -> None:
        self._secrets = (
            secrets
            if secrets is not None
            else [public_key, secret_key.get_secret_value()]
        )
        self._client = client
        self._base = base_url.rstrip("/")
        self._auth = (public_key, secret_key.get_secret_value())

    @classmethod
    def from_settings(
        cls, settings: Settings, client: httpx.AsyncClient
    ) -> LangfuseTracer | None:
        public = settings.langfuse_public_key.get_secret_value().strip()
        secret = settings.langfuse_secret_key.get_secret_value().strip()
        if not public or not secret:
            return None
        return cls(
            client,
            base_url=str(settings.langfuse_base_url),
            public_key=public,
            secret_key=settings.langfuse_secret_key,
            secrets=secret_values(settings),
        )

    async def send(self, events: list[dict[str, Any]]) -> None:
        def clean(value: Any) -> Any:
            if isinstance(value, str):
                return redact(value, self._secrets)
            if isinstance(value, dict):
                return {k: clean(v) for k, v in value.items()}
            if isinstance(value, list):
                return [clean(v) for v in value]
            return value

        response = await self._client.post(
            f"{self._base}/api/public/ingestion",
            json={"batch": clean(events)},
            auth=self._auth,
            timeout=5.0,
        )
        response.raise_for_status()
        if response.status_code == 207 and response.json().get("errors"):
            raise ValueError("langfuse_ingestion_errors")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def _event(kind: str, body: dict[str, Any]) -> dict[str, Any]:
    return {"type": kind, "id": uuid4().hex, "timestamp": _now(), "body": body}


@dataclass
class _Trace:
    id: str
    events: list[dict[str, Any]]


_active: ContextVar[_Trace | None] = ContextVar("langfuse_trace", default=None)


async def start_trace(
    request: Request, *, trace_id: str, query: str, name: str
) -> None:
    request.state.pipeline_trace_id = trace_id
    if getattr(request.app.state, "langfuse", None) is not None:
        body = {"id": trace_id, "timestamp": _now(), "name": name, "input": query}
        request.state.pipeline_trace = _Trace(trace_id, [_event("trace-create", body)])


@contextmanager
def bind_trace(request: Request) -> Iterator[None]:
    token = _active.set(getattr(request.state, "pipeline_trace", None))
    try:
        yield
    finally:
        _active.reset(token)


async def traced_stream[T](
    request: Request, events: AsyncIterator[T]
) -> AsyncIterator[T]:
    try:
        while True:
            with bind_trace(request):
                try:
                    event = await anext(events)
                except StopAsyncIteration:
                    return
            yield event
    finally:
        close = getattr(events, "aclose", None)
        if close is not None:
            with bind_trace(request):
                await close()


@contextmanager
def observation(name: str, *, generation: bool = False) -> Iterator[dict[str, Any]]:
    trace = _active.get()
    fields: dict[str, Any] = {}
    if trace is None:
        yield fields
        return
    start = _now()
    try:
        yield fields
    except Exception:
        fields["level"] = "ERROR"
        raise
    finally:
        body = {
            **fields,
            "name": name,
            "id": uuid4().hex,
            "traceId": trace.id,
            "startTime": start,
            "endTime": _now(),
        }
        trace.events.append(
            _event("generation-create" if generation else "span-create", body)
        )


def provider_fields(packet: object) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if not isinstance(packet, dict):
        return fields
    model = packet.get("model")
    if isinstance(model, str) and model:
        fields["model"] = model
    usage = packet.get("usage")
    if not isinstance(usage, dict):
        return fields
    details = {}
    for key, name in (
        ("prompt_tokens", "input"),
        ("completion_tokens", "output"),
        ("total_tokens", "total"),
    ):
        count = usage.get(key)
        if type(count) is int and count >= 0:
            details[name] = count
    if details:
        fields["usageDetails"] = details
    cost = usage.get("cost")
    if (
        isinstance(cost, (float, int))
        and not isinstance(cost, bool)
        and 0 <= cost <= 1e308
    ):
        fields["costDetails"] = {"total": cost}
        add_cost(float(cost))
    return fields


async def flush_trace(request: Request) -> None:
    trace = getattr(request.state, "pipeline_trace", None)
    if trace is None or not trace.events:
        return
    events, trace.events = trace.events, []
    try:
        await request.app.state.langfuse.send(events)
    except Exception:
        _LOG.warning("langfuse_unavailable")
