# ruff: noqa: E501
"""D-148: Langfuse — jeden ślad na sesję, span na krok (analiza, tura, plan, dokument, weryfikacja…)."""

from __future__ import annotations

import logging
import time
from typing import Any
from uuid import UUID

from ragger.langfuse_trace import LangfuseTracer, _span

_LOG = logging.getLogger(__name__)


class SessionTracer:
    def __init__(self, tracer: LangfuseTracer | None) -> None:
        self._tracer = tracer
        self._roots: dict[str, dict[str, Any]] = {}

    async def step(
        self,
        session_id: str,
        group_id: str,
        name: str,
        *,
        generation: bool = False,
        model: str | None = None,
        input: object = None,
        output: object = None,
        cost_usd: float | None = None,
        usage: dict[str, Any] | None = None,
        level: str | None = None,
        started_ns: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Błąd Langfuse nigdy nie psuje sesji."""
        if self._tracer is None:
            return
        try:
            trace_id = UUID(session_id).hex
            attrs = {
                "langfuse.session.id": session_id,
                "langfuse.trace.metadata.group_id": group_id,
                "langfuse.trace.tags": ["analyze_reindex"],
            }
            spans: list[dict[str, Any]] = []
            root = self._roots.get(session_id)
            if root is None:
                root = _span(
                    trace_id,
                    "analyze_reindex",
                    "analyze_reindex",
                    parent_id=None,
                    trace_attributes=attrs,
                )
                root["end"] = time.time_ns()
                self._roots[session_id] = root
                spans.append(root)
            span = _span(
                trace_id,
                "analyze_reindex",
                name,
                parent_id=root["span_id"],
                trace_attributes=attrs,
                generation=generation,
            )
            span["start"] = started_ns or span["start"]
            span["end"] = time.time_ns()
            fields = span["fields"]
            fields.update({"input": input, "output": output})
            if model:
                fields["model"] = model
            if level:
                fields["level"] = level
            if metadata:
                fields["metadata"] = metadata
            if usage:
                fields["usageDetails"] = {
                    k: usage[n]
                    for k, n in (
                        ("input", "prompt_tokens"),
                        ("output", "completion_tokens"),
                        ("total", "total_tokens"),
                    )
                    if isinstance(usage.get(n), int)
                }
            if cost_usd is not None:
                fields["costDetails"] = {"total": cost_usd}
            spans.append(span)
            await self._tracer.send(spans)
        except Exception:  # noqa: BLE001 - obserwowalność nie może psuć pracy
            _LOG.warning("analyze_reindex_langfuse_failed")
