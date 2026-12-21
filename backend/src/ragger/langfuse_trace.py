"""Request-scoped Langfuse tracing (OTLP/HTTP) for Search and Answer.

Full content (D-138, non-production): queries, fragments, prompts and answers.
Never credentials: configured secrets and key-shaped strings are redacted.
"""

from __future__ import annotations

import json
import logging
import re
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
from ragger.logging_safety import REDACTED, redact, secret_values
from ragger.request_context import client_id
from ragger.spend import add_cost

_LOG = logging.getLogger(__name__)
# Keys that are not ours to know in advance (client keys pasted into content).
_KEY_SHAPED = re.compile(
    r"rgr_[0-9a-f]{16}\.[A-Za-z0-9_-]+|\bsk-[A-Za-z0-9_-]{16,}|Bearer\s+[A-Za-z0-9._-]{16,}"
)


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

    def _clean(self, value: Any) -> Any:
        if isinstance(value, str):
            return _KEY_SHAPED.sub(REDACTED, redact(value, self._secrets))
        if isinstance(value, list):
            return [self._clean(item) for item in value]
        return value

    def _otlp(self, span: dict[str, Any]) -> dict[str, Any]:
        fields = span["fields"]
        values: dict[str, Any] = {
            **span["trace_attributes"],
            "langfuse.trace.name": span["trace_name"],
            "langfuse.observation.type": (
                "generation" if span["generation"] else "span"
            ),
            "langfuse.observation.level": fields.get("level"),
            "langfuse.observation.model.name": fields.get("model"),
            "langfuse.observation.prompt.name": fields.get("promptName"),
            "langfuse.observation.prompt.version": fields.get("promptVersion"),
        }
        for key in ("input", "output"):
            content = fields.get(key)
            if content is not None:
                values[f"langfuse.observation.{key}"] = (
                    content
                    if isinstance(content, str)
                    else json.dumps(content, ensure_ascii=False, default=str)
                )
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
                _attribute(key, self._clean(value))
                for key, value in values.items()
                if value is not None
            ],
        }
        if span["parent_id"] is not None:
            body["parentSpanId"] = span["parent_id"]
        return body


def _attribute(key: str, value: str | int | list[str]) -> dict[str, Any]:
    if isinstance(value, list):
        items = [{"stringValue": item} for item in value]
        return {"key": key, "value": {"arrayValue": {"values": items}}}
    kind = "intValue" if isinstance(value, int) else "stringValue"
    return {"key": key, "value": {kind: value}}


def _span(
    trace_id: str,
    trace_name: str,
    name: str,
    *,
    parent_id: str | None,
    trace_attributes: dict[str, Any],
    generation: bool = False,
) -> dict[str, Any]:
    return {
        "trace_attributes": trace_attributes,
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


def _trace_attributes(request: Request, conversation_id: str | None) -> dict[str, Any]:
    """Trace-level filters, copied to every span as Langfuse v4 expects."""
    conversation = client_id(request, "X-Conversation-Id") or conversation_id
    app_name = getattr(request.state, "app_name", None)
    attributes = {
        "langfuse.session.id": client_id(request, "X-Session-Id") or conversation,
        "langfuse.user.id": client_id(request, "X-User-Id"),
        "langfuse.trace.tags": [f"app:{app_name}"] if app_name else None,
        "langfuse.trace.metadata.app_name": app_name,
        "langfuse.trace.metadata.conversation_id": conversation,
        "langfuse.trace.metadata.request_id": client_id(request, "X-Request-Id"),
    }
    return {key: value for key, value in attributes.items() if value}


async def start_trace(
    request: Request,
    *,
    trace_id: str,
    name: str,
    input: object = None,
    conversation_id: str | None = None,
) -> None:
    request.state.pipeline_trace_id = trace_id
    if getattr(request.app.state, "langfuse", None) is not None:
        root = _span(
            trace_id,
            name,
            name,
            parent_id=None,
            trace_attributes=_trace_attributes(request, conversation_id),
        )
        root["fields"]["input"] = input
        request.state.pipeline_trace = _Trace(root, [])


def set_trace_output(name: str, output: object) -> None:
    """Output of the whole request; a nested search inside an answer is ignored."""
    trace = _active.get()
    if trace is not None and trace.root["name"] == name:
        trace.root["fields"]["output"] = output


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
        trace_attributes=trace.root["trace_attributes"],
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
    """Model, tokens and cost of a provider packet; the cost counts as spend."""
    fields = usage_fields(packet)
    if "costDetails" in fields:
        add_cost(float(fields["costDetails"]["total"]))
    return fields


def usage_fields(packet: object) -> dict[str, Any]:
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
