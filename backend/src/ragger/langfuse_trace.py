"""Request-scoped Langfuse tracing (OTLP/HTTP) for Search and Answer.

Technical metadata only (D-137): no queries, fragments, answers or user data.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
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

    async def send(self, spans: list[dict[str, Any]]) -> None:
        payload = {
            "resourceSpans": [
                {
                    "resource": {"attributes": [_attribute("service.name", "ragger")]},
                    "scopeSpans": [
                        {
                            "scope": {"name": "ragger"},
                            "spans": [self._otlp(span) for span in spans],
                        }
                    ],
                }
            ]
        }
        response = await self._client.post(
            f"{self._base}/api/public/otel/v1/traces",
            json=payload,
            auth=self._auth,
            headers={"x-langfuse-ingestion-version": "4"},
            timeout=5.0,
        )
        response.raise_for_status()
        if response.content and int(
            response.json().get("partialSuccess", {}).get("rejectedSpans", 0)
        ):
            raise ValueError("langfuse_rejected_spans")

    def _otlp(self, span: dict[str, Any]) -> dict[str, Any]:
        fields = span["fields"]
        values: dict[str, Any] = {
            "langfuse.trace.name": span["trace_name"],
            "langfuse.observation.type": (
                "generation" if span["generation"] else "span"
            ),
            "langfuse.observation.level": fields.get("level"),
            "langfuse.observation.model.name": fields.get("model"),
            "langfuse.observation.prompt.name": fields.get("promptName"),
            "langfuse.observation.prompt.version": fields.get("promptVersion"),
        }
        for key, name in (
            ("usageDetails", "usage_details"),
            ("costDetails", "cost_details"),
        ):
            if key in fields:
                values[f"langfuse.observation.{name}"] = json.dumps(fields[key])
        for key, value in fields.get("metadata", {}).items():
            values[f"langfuse.observation.metadata.{key}"] = (
                value if isinstance(value, str) or value is None else json.dumps(value)
            )
        body = {
            "traceId": span["trace_id"],
            "spanId": span["span_id"],
            "name": span["name"],
            "startTimeUnixNano": str(span["start"]),
            "endTimeUnixNano": str(span["end"]),
            "attributes": [
                _attribute(
                    key,
                    redact(value, self._secrets) if isinstance(value, str) else value,
                )
                for key, value in values.items()
                if value is not None
            ],
        }
        if span["parent_id"] is not None:
            body["parentSpanId"] = span["parent_id"]
        return body


def _attribute(key: str, value: str | int) -> dict[str, Any]:
    kind = "intValue" if isinstance(value, int) else "stringValue"
    return {"key": key, "value": {kind: value}}


def _span(
    trace_id: str,
    trace_name: str,
    name: str,
    *,
    parent_id: str | None,
    generation: bool = False,
) -> dict[str, Any]:
    return {
        "trace_id": trace_id,
        "trace_name": trace_name,
        "span_id": uuid4().hex[:16],
        "parent_id": parent_id,
        "name": name,
        "generation": generation,
        "start": time.time_ns(),
        "end": None,
        "fields": {},
    }


@dataclass
class _Trace:
    root: dict[str, Any]
    spans: list[dict[str, Any]]


_active: ContextVar[_Trace | None] = ContextVar("langfuse_trace", default=None)


async def start_trace(request: Request, *, trace_id: str, name: str) -> None:
    request.state.pipeline_trace_id = trace_id
    if getattr(request.app.state, "langfuse", None) is not None:
        root = _span(trace_id, name, name, parent_id=None)
        request.state.pipeline_trace = _Trace(root, [])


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
    if trace is None:
        yield {}
        return
    span = _span(
        trace.root["trace_id"],
        trace.root["trace_name"],
        name,
        parent_id=trace.root["span_id"],
        generation=generation,
    )
    fields: dict[str, Any] = span["fields"]
    try:
        yield fields
    except Exception:
        fields["level"] = "ERROR"
        raise
    finally:
        span["end"] = time.time_ns()
        trace.spans.append(span)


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
    if trace is None:
        return
    spans, trace.spans = trace.spans, []
    # The root span closes with the first flush and is sent exactly once.
    if trace.root["end"] is None:
        trace.root["end"] = time.time_ns()
        spans.insert(0, trace.root)
    if not spans:
        return
    try:
        await request.app.state.langfuse.send(spans)
    except httpx.HTTPStatusError as exc:
        _LOG.warning("langfuse_unavailable status=%s", exc.response.status_code)
    except Exception:
        _LOG.warning("langfuse_unavailable")
