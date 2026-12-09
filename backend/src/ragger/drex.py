"""Drex Max noul pre-filter via OpenRouter Decisions API (IDX-05)."""

from __future__ import annotations

import asyncio
import math
from collections.abc import Sequence
from dataclasses import dataclass
from time import perf_counter
from typing import TYPE_CHECKING

import httpx

from ragger.contracts.chunks import chunk_from_index_payload
from ragger.contracts.search import DrexRejectedItem, Source, TraceCandidate
from ragger.langfuse_trace import observation, provider_fields

if TYPE_CHECKING:
    from ragger.search import FusedCandidate

MODEL = "nace-ai/drex-max"
ENDPOINT = "https://openrouter.ai/api/alpha/decisions"
P_YES_THRESHOLD = 0.75
MAX_CANDIDATES = 30
# OpenRouter Decisions API allows at most 16 questions per request.
DECISIONS_MAX_QUESTIONS = 16
# OpenRouter Decisions on up to 30 chunks often needs >1 s; owner budget = 5 s.
DREX_BUDGET_MS = 5000.0

_NOUL_CRITERIA = {
    "true": "Fragment zawiera treść potrzebną do odpowiedzi na pytanie.",
    "false": "Fragment nie odpowiada na pytanie lub jest nieistotny.",
}


class DrexUnavailable(Exception):
    """Paid boundary skipped; search should fall back without filtering."""


@dataclass(frozen=True)
class DrexFilterResult:
    survivors: tuple[FusedCandidate, ...]
    rejected: tuple[DrexRejectedItem, ...]
    scores: dict[str, float]
    skipped: bool
    elapsed_ms: float


class OpenRouterDrexNoul:
    def __init__(
        self,
        client: httpx.AsyncClient,
        api_key: str,
        *,
        timeout: float = 30,
    ) -> None:
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("invalid drex configuration")
        self._client = client
        self._api_key = api_key
        self.timeout = timeout

    def _questions_payload(
        self, query: str, batch: Sequence[FusedCandidate]
    ) -> dict[str, dict[str, object]]:
        questions: dict[str, dict[str, object]] = {}
        for candidate in batch:
            chunk = chunk_from_index_payload(candidate.point.payload)
            questions[candidate.chunk_id] = {
                "type": "noul",
                "instructions": (
                    f"Pytanie użytkownika: {query}\n\n"
                    f"Fragment dokumentu:\n{chunk.text}\n\n"
                    "Czy fragment odpowiada na pytanie użytkownika?"
                ),
                "criteria": _NOUL_CRITERIA,
            }
        return questions

    async def _decide(
        self, query: str, questions: dict[str, dict[str, object]]
    ) -> dict[str, float]:
        """One Decisions call; P(yes) per question id, or `DrexUnavailable`."""
        if not questions:
            return {}
        try:
            with observation("drex_batch", generation=True) as generation:
                generation["model"] = MODEL
                response = await self._client.post(
                    ENDPOINT,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={
                        "model": MODEL,
                        "state": {"query": query},
                        "questions": questions,
                    },
                    timeout=self.timeout,
                    follow_redirects=False,
                )
                response.raise_for_status()
                payload = response.json()
                generation.update(provider_fields(payload))
                answers = payload.get("answers") or {}
        except Exception:
            raise DrexUnavailable("drex_skipped") from None
        scores: dict[str, float] = {}
        for key in questions:
            entry = answers.get(key)
            if not isinstance(entry, dict):
                raise DrexUnavailable("drex_skipped")
            raw = entry.get("noul")
            if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                raise DrexUnavailable("drex_skipped")
            p_yes = float(raw)
            if not math.isfinite(p_yes):
                raise DrexUnavailable("drex_skipped")
            scores[key] = p_yes
        return scores

    async def judge(self, query: str, prompts: dict[str, str]) -> dict[str, float]:
        """AG-02/AG-03: yes/no `noul` per id for free-form instructions."""
        scores: dict[str, float] = {}
        items = list(prompts.items())
        for i in range(0, len(items), DECISIONS_MAX_QUESTIONS):
            batch: dict[str, dict[str, object]] = {
                key: {
                    "type": "noul",
                    "instructions": text,
                    "criteria": _NOUL_CRITERIA,
                }
                for key, text in items[i : i + DECISIONS_MAX_QUESTIONS]
            }
            scores.update(await self._decide(query, batch))
        return scores

    async def _score_batch(
        self, query: str, batch: Sequence[FusedCandidate]
    ) -> dict[str, float]:
        return await self._decide(query, self._questions_payload(query, batch))

    async def score_candidates(
        self, query: str, candidates: Sequence[FusedCandidate]
    ) -> dict[str, float]:
        if not self._api_key:
            raise DrexUnavailable("drex_skipped")
        if not candidates:
            return {}
        limited = list(candidates[:MAX_CANDIDATES])
        batches = [
            limited[i : i + DECISIONS_MAX_QUESTIONS]
            for i in range(0, len(limited), DECISIONS_MAX_QUESTIONS)
        ]
        batch_scores = await asyncio.gather(
            *(self._score_batch(query, batch) for batch in batches)
        )
        scores: dict[str, float] = {}
        for part in batch_scores:
            scores.update(part)
        return scores


def drex_trace(
    fused: list[FusedCandidate], scores: dict[str, float]
) -> list[TraceCandidate]:
    return [
        TraceCandidate(
            chunk_id=c.chunk_id,
            rank=rank,
            score=c.score,
            p_yes=scores.get(c.chunk_id),
            bm25=None,
            knn=None,
        )
        for rank, c in enumerate(fused, 1)
    ]


def apply_drex_scores(
    fused: list[FusedCandidate],
    scores: dict[str, float],
) -> tuple[tuple[FusedCandidate, ...], tuple[DrexRejectedItem, ...]]:
    survivors: list[FusedCandidate] = []
    rejected: list[DrexRejectedItem] = []
    for candidate in fused:
        p_yes = scores.get(candidate.chunk_id)
        if p_yes is None:
            continue
        if p_yes >= P_YES_THRESHOLD:
            survivors.append(candidate)
            continue
        chunk = chunk_from_index_payload(candidate.point.payload)
        rejected.append(
            DrexRejectedItem(
                chunk_id=candidate.chunk_id,
                source=Source(label=f"{chunk.title}, s. {chunk.page}"),
                page=chunk.page,
                p_yes=p_yes,
            )
        )
    return tuple(survivors), tuple(rejected)


async def filter_with_drex(
    drex: OpenRouterDrexNoul | None,
    query: str,
    fused: list[FusedCandidate],
) -> DrexFilterResult:
    start = perf_counter()
    if drex is None:
        return DrexFilterResult(
            survivors=tuple(fused),
            rejected=(),
            scores={},
            skipped=True,
            elapsed_ms=0.0,
        )
    try:
        scores = await asyncio.wait_for(
            drex.score_candidates(query, fused),
            timeout=DREX_BUDGET_MS / 1000,
        )
    except TimeoutError:
        elapsed = (perf_counter() - start) * 1000
        return DrexFilterResult(
            survivors=tuple(fused),
            rejected=(),
            scores={},
            skipped=True,
            elapsed_ms=elapsed,
        )
    except DrexUnavailable:
        elapsed = (perf_counter() - start) * 1000
        return DrexFilterResult(
            survivors=tuple(fused),
            rejected=(),
            scores={},
            skipped=True,
            elapsed_ms=elapsed,
        )
    survivors, rejected = apply_drex_scores(fused, scores)
    elapsed = (perf_counter() - start) * 1000
    return DrexFilterResult(
        survivors=survivors,
        rejected=rejected,
        scores=scores,
        skipped=False,
        elapsed_ms=elapsed,
    )
