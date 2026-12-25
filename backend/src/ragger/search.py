"""R0 retrieval: ACL is applied by Qdrant before each top-k selection."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from qdrant_client import models as m

from ragger.bm25 import PolishBM25
from ragger.contracts.index import IndexingError
from ragger.contracts.search import SearchTrace, StagePos, TraceCandidate
from ragger.embeddings import MODEL as EMBEDDING_MODEL
from ragger.embeddings import OpenRouterEmbeddings
from ragger.evidence import EVIDENCE_WEIGHT, evidence_score, required_terms, wants_value
from ragger.langfuse_trace import observation
from ragger.qdrant import Principal, QdrantIndex, Scope, acl_filter

if TYPE_CHECKING:
    from ragger.decisions import OpenRouterDecisions
    from ragger.rerank import OpenRouterRerank

# D-129 default; Settings.retrieval_top_k / RETRIEVAL_TOP_K override via SearchPipeline.
DEFAULT_RETRIEVAL_TOP_K = 30


def candidate_metadata(ranking: Iterable[tuple[str, float]]) -> dict[str, object]:
    candidates = [{"id": key, "score": score} for key, score in ranking]
    top = candidates[0] if candidates else {}
    return {
        "candidate_count": len(candidates),
        "top_id": top.get("id"),
        "top_score": top.get("score"),
        "candidates": candidates,
    }


def candidate_content(
    rows: Iterable[tuple[str, float, dict[str, object] | None]],
) -> list[dict[str, object]]:
    """Chunks with their text for the trace (D-138)."""
    keys = ("doc_id", "title", "page", "text")
    return [
        {"id": key, "score": score} | {name: (payload or {}).get(name) for name in keys}
        for key, score, payload in rows
    ]


@dataclass
class Retrieval:
    bm25: list[m.ScoredPoint]
    knn: list[m.ScoredPoint]
    degraded: list[str]
    # Per-leg durations (embedding, knn, bm25); exposed only with debug=true.
    timings_ms: dict[str, float] = field(default_factory=dict)


class SearchPipeline:
    def __init__(
        self,
        index: QdrantIndex,
        bm25: PolishBM25,
        embeddings: OpenRouterEmbeddings,
        decisions: OpenRouterDecisions | None = None,
        reranker: OpenRouterRerank | None = None,
        *,
        retrieval_top_k: int = DEFAULT_RETRIEVAL_TOP_K,
    ):
        self.index = index
        self.bm25 = bm25
        self.embeddings = embeddings
        self.decisions = decisions
        self.reranker = reranker
        self.retrieval_top_k = retrieval_top_k

    async def _embed_traced(self, query: str) -> list[float]:
        """Query embedding as its own span: model, duration, cache hit (no content)."""
        with observation("embedding") as span:
            is_cached = getattr(self.embeddings, "is_cached", None)
            metadata: dict[str, object] = {"model": EMBEDDING_MODEL}
            if callable(is_cached):
                metadata["cache_hit"] = bool(is_cached(query))
            span["model"] = EMBEDDING_MODEL
            span["metadata"] = metadata
            started = time.perf_counter()
            try:
                return await self.embeddings.embed_query(query)
            finally:
                metadata["duration_ms"] = round(
                    (time.perf_counter() - started) * 1000, 1
                )

    async def retrieve(
        self,
        query: str,
        principal: Principal | None,
        scope: Scope | None = None,
        *,
        bm25_enabled: bool = True,
        knn_enabled: bool = True,
    ) -> Retrieval:
        acl_filter(
            principal, scope
        )  # Reject missing identity before any provider cost.
        if not self.index.ready:
            raise IndexingError("index_unavailable")
        if not bm25_enabled and not knn_enabled:
            raise IndexingError("index_unavailable")
        limit = self.retrieval_top_k
        timings: dict[str, float] = {}

        async def sparse() -> list[m.ScoredPoint]:
            with observation("bm25") as span:
                started = time.perf_counter()
                try:
                    vector = await asyncio.to_thread(self.bm25.query, query)
                except Exception:
                    raise IndexingError("index_unavailable") from None
                points = await self.index.query(
                    principal=principal,
                    scope=scope,
                    vector=vector,
                    using="sparse",
                    limit=limit,
                )
                timings["bm25"] = (time.perf_counter() - started) * 1000
                span["metadata"] = candidate_metadata(
                    (str(p.id), p.score) for p in points
                )
                span["input"] = query
                span["output"] = candidate_content(
                    (str(p.id), p.score, p.payload) for p in points
                )
                return points

        async def dense() -> tuple[list[m.ScoredPoint], list[str]]:
            with observation("knn") as span:
                started = time.perf_counter()
                try:
                    vector = await self._embed_traced(query)
                except IndexingError as exc:
                    if exc.code != "embedding_unavailable":
                        raise
                    span["metadata"] = candidate_metadata(()) | {"degraded": True}
                    return [], ["embedding_unavailable"]
                finally:
                    timings["embedding"] = (time.perf_counter() - started) * 1000
                queried = time.perf_counter()
                points = await self.index.query(
                    principal=principal,
                    scope=scope,
                    vector=vector,
                    using="dense",
                    limit=limit,
                )
                timings["knn"] = (time.perf_counter() - queried) * 1000
                span["metadata"] = candidate_metadata(
                    (str(p.id), p.score) for p in points
                )
                span["input"] = query
                span["output"] = candidate_content(
                    (str(p.id), p.score, p.payload) for p in points
                )
                return points, []

        # TaskGroup cancels the sibling on failure; no orphan paid task after error.
        if bm25_enabled and knn_enabled:
            try:
                async with asyncio.TaskGroup() as group:
                    bm25_task = group.create_task(sparse())
                    knn_task = group.create_task(dense())
            except Exception:
                raise IndexingError("index_unavailable") from None
            knn, degraded = knn_task.result()
            return Retrieval(bm25_task.result(), knn, degraded, timings)
        if bm25_enabled:
            try:
                return Retrieval(await sparse(), [], [], timings)
            except Exception:
                raise IndexingError("index_unavailable") from None
        try:
            knn, degraded = await dense()
        except Exception:
            raise IndexingError("index_unavailable") from None
        return Retrieval([], knn, degraded, timings)


@dataclass
class FusedCandidate:
    chunk_id: str
    point: m.ScoredPoint
    score: float
    bm25: tuple[int | None, float | None] = (None, None)
    knn: tuple[int | None, float | None] = (None, None)
    evidence: float = 0.0


def fuse(retrieval: Retrieval, query: str | None = None) -> list[FusedCandidate]:
    """RRF k=60, equal weights; stable ID ordering breaks equal-score ties.

    With a value-seeking `query` (fee, price, rate) a fragment that carries the value
    next to the asked concepts gets a bounded bonus (RG-EVIDENCE-RANKING)."""
    candidates: dict[str, FusedCandidate] = {}
    for stage, points in (("bm25", retrieval.bm25), ("knn", retrieval.knn)):
        for rank, point in enumerate(points, 1):
            key = str(point.id)
            candidate = candidates.setdefault(key, FusedCandidate(key, point, 0.0))
            candidate.score += 1 / (60 + rank)
            if stage == "bm25":
                candidate.bm25 = (rank, point.score)
            else:
                candidate.knn = (rank, point.score)
    if query is not None and wants_value(query):
        terms = required_terms(query)
        for candidate in candidates.values():
            text = (candidate.point.payload or {}).get("text")
            if isinstance(text, str):
                candidate.evidence = evidence_score(terms, text)
                candidate.score += EVIDENCE_WEIGHT * candidate.evidence
    return sorted(candidates.values(), key=lambda c: (-c.score, c.chunk_id))[:30]


def stage_trace(retrieval: Retrieval, fused: list[FusedCandidate]) -> SearchTrace:
    """Technical candidate metadata only; text remains in result fragments."""
    return SearchTrace(
        bm25=[
            TraceCandidate(chunk_id=str(p.id), rank=i, score=p.score)
            for i, p in enumerate(retrieval.bm25, 1)
        ],
        knn=[
            TraceCandidate(chunk_id=str(p.id), rank=i, score=p.score)
            for i, p in enumerate(retrieval.knn, 1)
        ],
        rrf=[
            TraceCandidate(
                chunk_id=p.chunk_id,
                rank=i,
                score=p.score,
                bm25=StagePos(rank=p.bm25[0], score=p.bm25[1]),
                knn=StagePos(rank=p.knn[0], score=p.knn[1]),
            )
            for i, p in enumerate(fused, 1)
        ],
    )
