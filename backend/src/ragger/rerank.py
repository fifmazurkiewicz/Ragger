"""Bounded OpenRouter reranking of ACL-scoped decision-filter survivors (IDX-06)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from time import perf_counter
from typing import TYPE_CHECKING

import httpx

from ragger.contracts.chunks import chunk_from_index_payload
from ragger.langfuse_trace import observation, provider_fields

if TYPE_CHECKING:
    from ragger.search import FusedCandidate

MODEL = "cohere/rerank-5-pro"
ENDPOINT = "https://openrouter.ai/api/v1/rerank"


@dataclass(frozen=True)
class RerankResult:
    ranked: tuple[FusedCandidate, ...]
    scores: dict[str, float]
    skipped: bool
    elapsed_ms: float
    # Intentional bypass (D-147), not a degradation: no `rerank_skipped` flag.
    bypassed: bool = False


class OpenRouterRerank:
    def __init__(self, client: httpx.AsyncClient, api_key: str, top_n: int = 5) -> None:
        self._client = client
        self._api_key = api_key
        self.top_n = top_n  # final results kept by the rerank stage (default 5)

    async def score(
        self,
        query: str,
        candidates: Sequence[FusedCandidate],
        top_n: int | None = None,
    ) -> list[tuple[int, float]]:
        keep = min(top_n or self.top_n, len(candidates))
        with observation("cohere_rerank", generation=True) as generation:
            generation["model"] = MODEL
            documents = [
                chunk_from_index_payload(c.point.payload).text for c in candidates
            ]
            generation["input"] = {"query": query, "documents": documents}
            response = await self._client.post(
                ENDPOINT,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": MODEL,
                    "query": query,
                    "documents": documents,
                    "top_n": keep,
                },
                timeout=15,
                follow_redirects=False,
            )
            response.raise_for_status()
            payload = response.json()
            generation.update(provider_fields(payload))
            rows = payload["results"]
            generation["output"] = rows
        if not isinstance(rows, list) or len(rows) != keep:
            raise ValueError("invalid rerank response")
        result: list[tuple[int, float]] = []
        seen: set[int] = set()
        for row in rows:
            index, score = row["index"], row["relevance_score"]
            if (
                type(index) is not int
                or not 0 <= index < len(candidates)
                or index in seen
                or type(score) not in (int, float)
                or not math.isfinite(score)
                or not 0 <= score <= 1
            ):
                raise ValueError("invalid rerank response")
            seen.add(index)
            result.append((index, float(score)))
        return sorted(result, key=lambda item: -item[1])


async def rerank_candidates(
    reranker: OpenRouterRerank | None,
    query: str,
    candidates: Sequence[FusedCandidate],
    top_n: int | None = None,
) -> RerankResult:
    """`top_n` overrides the configured number of kept results for this call."""
    start = perf_counter()
    if not candidates:
        return RerankResult((), {}, False, 0.0)
    fallback = tuple(candidates[: top_n or getattr(reranker, "top_n", 5)])
    if reranker is None or not reranker._api_key:
        return RerankResult(fallback, {}, True, 0.0)
    try:
        scores = await (
            reranker.score(query, candidates)
            if top_n is None
            else reranker.score(query, candidates, top_n)
        )
    except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
        return RerankResult(fallback, {}, True, (perf_counter() - start) * 1000)
    return RerankResult(
        tuple(candidates[i] for i, _ in scores),
        {candidates[i].chunk_id: score for i, score in scores},
        False,
        (perf_counter() - start) * 1000,
    )
