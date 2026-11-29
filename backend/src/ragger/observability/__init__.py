"""Langfuse tracing (QA-01, D-31/D-35/D-76): optional, never breaks product work."""

from ragger.observability.langfuse_client import LangfuseHttpSink
from ragger.observability.tracing import (
    Candidate,
    EmbeddingUsage,
    EventSink,
    Span,
    Stage,
    Trace,
    Tracer,
    build_tracer,
)

__all__ = [
    "Candidate",
    "EmbeddingUsage",
    "EventSink",
    "LangfuseHttpSink",
    "Span",
    "Stage",
    "Trace",
    "Tracer",
    "build_tracer",
]
