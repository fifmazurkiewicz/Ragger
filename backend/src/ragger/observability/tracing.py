"""Trace/span API on top of a pluggable `EventSink` (Langfuse ingestion events).

Rules (AGENTS.md, D-76): disabled without LANGFUSE_* keys; every call here is
best effort and swallows its own failures, so tracing can never fail a job or a
request. Ingest passes technical metadata only. Search/answer explicitly pass full query
input and result output per D-120; credentials and exception messages are excluded.

Search stages (IDX-07): `trace = tracer.trace("search"); with trace.stage(
Stage.RRF) as s: s.candidates(items)`. `trace.trace_id` is what /v1/search
returns to the client.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from types import TracebackType
from typing import TYPE_CHECKING, Any, Protocol
from uuid import uuid4

if TYPE_CHECKING:
    from ragger.config import Settings

log = logging.getLogger("ragger.observability")

MAX_CANDIDATES = 100  # per stage, to keep events small


class Stage(StrEnum):
    """Query pipeline stages (docs/quality-vision.md, section 5)."""

    BM25 = "bm25"
    KNN = "knn"
    RRF = "rrf"
    DREX = "drex_max"
    COHERE = "cohere_rerank"
    LLM = "llm_answer"


class EventSink(Protocol):
    """Where Langfuse ingestion events go. Must not raise (the Tracer guards anyway)."""

    def emit(self, event: dict[str, Any]) -> None: ...

    def flush(self, timeout: float = 5.0) -> None: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class Candidate:
    chunk_id: str
    rank: int
    score: float | None = None
    p: float | None = None  # Drex Max P(yes)


@dataclass(frozen=True)
class EmbeddingUsage:
    """Reported by an indexer in `last_embedding_usage` after `index_chunks`."""

    model: str
    tokens: int
    cost_usd: float | None = None


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _event(kind: str, body: dict[str, Any]) -> dict[str, Any]:
    return {"id": str(uuid4()), "type": kind, "timestamp": _now(), "body": body}


class Span:
    def __init__(self, trace: Trace, name: str, metadata: dict[str, Any]) -> None:
        self._trace = trace
        self._id = str(uuid4())
        self._name = name
        self._meta = dict(metadata)
        self._output: dict[str, Any] | None = None
        self._start = _now()
        self._t0 = time.monotonic()
        self._level = "DEFAULT"
        self._done = False

    def set(self, **metadata: Any) -> None:
        self._meta.update(metadata)

    def candidates(self, items: Sequence[Candidate]) -> None:
        """Ranked candidates after this stage (IDX-07): ID, rank, score, P."""
        self._output = {
            "count": len(items),
            "candidates": [
                {"chunk_id": c.chunk_id, "rank": c.rank, "score": c.score, "p": c.p}
                for c in items[:MAX_CANDIDATES]
            ],
        }

    def end(self, error: str | None = None) -> None:
        if self._done:
            return
        self._done = True
        if error is not None:
            self._level = "ERROR"
            self._meta["error"] = error
        self._meta["duration_ms"] = round((time.monotonic() - self._t0) * 1000, 1)
        body: dict[str, Any] = {
            "id": self._id,
            "traceId": self._trace.trace_id,
            "name": self._name,
            "startTime": self._start,
            "endTime": _now(),
            "metadata": self._meta,
            "level": self._level,
        }
        if self._output is not None:
            body["output"] = self._output
        self._trace._send("span-create", body)

    def __enter__(self) -> Span:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        # Only the exception class is recorded: messages may carry user content.
        self.end(error=exc_type.__name__ if exc_type else None)


class Trace:
    def __init__(
        self,
        tracer: Tracer,
        name: str,
        trace_id: str,
        metadata: dict[str, Any],
        input: Any = None,
    ) -> None:
        self._tracer = tracer
        self.name = name
        self.trace_id = trace_id
        self._input = input
        self._meta = dict(metadata)
        self._ended = False
        self._send("trace-create", self._body())

    def _body(self, **extra: Any) -> dict[str, Any]:
        return {
            "id": self.trace_id,
            "name": self.name,
            "input": self._input,
            "metadata": self._meta,
            **extra,
        }

    def _send(self, kind: str, body: dict[str, Any]) -> None:
        self._tracer._emit(_event(kind, body))

    def update(self, **metadata: Any) -> None:
        self._meta.update(metadata)

    def span(self, name: str, **metadata: Any) -> Span:
        return Span(self, name, metadata)

    def stage(self, stage: Stage, **metadata: Any) -> Span:
        """Span for one search pipeline stage (use as a context manager)."""
        return Span(self, stage.value, metadata)

    def embedding(self, usage: EmbeddingUsage, **metadata: Any) -> None:
        """Embedding tokens and cost as a generation observation."""
        body: dict[str, Any] = {
            "id": str(uuid4()),
            "traceId": self.trace_id,
            "name": "embedding",
            "model": usage.model,
            "startTime": _now(),
            "endTime": _now(),
            "usageDetails": {"input": usage.tokens},
            "metadata": metadata,
        }
        if usage.cost_usd is not None:
            body["costDetails"] = {"total": usage.cost_usd}
        self._send("generation-create", body)

    def end(self, **output: Any) -> None:
        """Finish the trace (upsert with output); safe to call twice."""
        if self._ended:
            return
        self._ended = True
        self._send("trace-create", self._body(output=output))


class Tracer:
    """Disabled (no sink) → every method is a cheap no-op; events are dropped."""

    def __init__(self, sink: EventSink | None = None) -> None:
        self._sink = sink

    @property
    def enabled(self) -> bool:
        return self._sink is not None

    def trace(
        self,
        name: str,
        *,
        trace_id: str | None = None,
        input: Any = None,
        **metadata: Any,
    ) -> Trace:
        return Trace(self, name, trace_id or uuid4().hex, metadata, input)

    def _emit(self, event: dict[str, Any]) -> None:
        if self._sink is None:
            return
        try:
            self._sink.emit(event)
        except Exception as exc:  # tracing must never break product work
            log.warning("trace_emit_failed error=%s", type(exc).__name__)

    def flush(self, timeout: float = 5.0) -> None:
        self._guard(lambda s: s.flush(timeout))

    def close(self) -> None:
        self._guard(lambda s: s.close())

    def _guard(self, fn: Any) -> None:
        if self._sink is None:
            return
        try:
            fn(self._sink)
        except Exception as exc:
            log.warning("trace_sink_failed error=%s", type(exc).__name__)


def build_tracer(settings: Settings) -> Tracer:
    """Enabled only when both Langfuse keys are set; otherwise a no-op tracer."""
    public = settings.langfuse_public_key.get_secret_value().strip()
    secret = settings.langfuse_secret_key.get_secret_value().strip()
    if not public or not secret:
        return Tracer(None)
    from ragger.observability.langfuse_client import LangfuseHttpSink

    return Tracer(LangfuseHttpSink(public, secret, str(settings.langfuse_base_url)))
