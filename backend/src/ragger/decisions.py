"""Decision-stage `noul` filter: Gemini Decisions via OpenRouter (IDX-05, D-140)."""

from __future__ import annotations

import asyncio
import logging
import math
import re
from collections.abc import Sequence
from contextvars import ContextVar
from dataclasses import dataclass
from time import perf_counter
from typing import TYPE_CHECKING

import httpx

from ragger.contracts.chunks import chunk_from_index_payload
from ragger.contracts.search import (
    DEFAULT_GEMINI_DECISION_MODEL,
    GeminiDecisionsRejectedItem,
    TraceCandidate,
    source_for,
)
from ragger.langfuse_trace import observation, provider_fields

if TYPE_CHECKING:
    from ragger.search import FusedCandidate

_LOG = logging.getLogger(__name__)
ENDPOINT = "https://openrouter.ai/api/alpha/decisions"
P_YES_THRESHOLD = 0.75
MAX_CANDIDATES = 30
# OpenRouter Decisions API allows at most 16 questions per request.
DECISIONS_MAX_QUESTIONS = 16
# Decision stage, D-128: the 5 s budget is SOFT (the
# stage is flagged "over budget" but its result is awaited and used); only the hard
# safety limit skips the stage (reason `timeout`). Configurable: DECISION_HARD_LIMIT_S.
DECISION_SOFT_BUDGET_MS = 5000.0
DECISION_HARD_LIMIT_MS = 15000.0
# Retry-After style hints above this are not worth waiting for (and rarely fit).
_RETRY_AFTER_MAX_S = 30.0
_RETRY_IN = re.compile(r"retry in (\d+(?:\.\d+)?)\s*s", re.IGNORECASE)
# Soft per-request cost cap for decision filters.
DECISION_COST_BUDGET_USD = 0.05

_NOUL_CRITERIA = {
    "true": "Fragment zawiera treść potrzebną do odpowiedzi na pytanie.",
    "false": "Fragment nie odpowiada na pytanie lub jest nieistotny.",
}


class DecisionUnavailable(Exception):
    """Paid boundary skipped; search should fall back without filtering.

    `reason` is a short machine code (no provider text, no query): `no_api_key`,
    `http_<status>`, `timeout`, `network`, `invalid_json`, `reasoning_tokens`,
    `bad_answer`, `cost_budget`."""

    def __init__(self, reason: str = "provider_error") -> None:
        super().__init__(reason)
        self.reason = reason


def _failure_reason(exc: BaseException) -> str:
    if isinstance(exc, DecisionUnavailable):
        return exc.reason
    if isinstance(exc, httpx.HTTPStatusError):
        return f"http_{exc.response.status_code}"
    if isinstance(exc, httpx.TimeoutException):
        return "timeout"
    if isinstance(exc, httpx.HTTPError):
        return "network"
    if isinstance(exc, ValueError):  # response.json() on a non-JSON body
        return "invalid_json"
    return "provider_error"


@dataclass
class _Call:
    """Per-filter call state shared with concurrent batches (via ContextVar)."""

    deadline: float
    retry_after_s: float | None = None


_CALL: ContextVar[_Call | None] = ContextVar("decision_call", default=None)


def _retry_hint_s(response: httpx.Response) -> float | None:
    """Seconds the provider asks us to wait (Retry-After or "retry in 5s")."""
    header = response.headers.get("retry-after")
    if header:
        try:
            return float(header)
        except ValueError:
            pass
    match = _RETRY_IN.search(response.text[:2000])
    return float(match.group(1)) if match else None


@dataclass(frozen=True)
class DecisionFilterResult:
    survivors: tuple[FusedCandidate, ...]
    rejected: tuple[GeminiDecisionsRejectedItem, ...]
    scores: dict[str, float]
    skipped: bool
    elapsed_ms: float
    """None | disabled | timeout | `DecisionUnavailable.reason` (http_429, ...)."""
    skip_reason: str | None = None
    # D-128: soft budget flag (result used) and the one 429 retry (seconds waited).
    soft_budget_exceeded: bool = False
    retry_after_s: float | None = None


class OpenRouterDecisions:
    def __init__(
        self,
        client: httpx.AsyncClient,
        api_key: str,
        *,
        model: str = DEFAULT_GEMINI_DECISION_MODEL,
        timeout: float = 30,
        observation_name: str = "gemini_decisions_batch",
    ) -> None:
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("invalid decision configuration")
        if not model.strip():
            raise ValueError("invalid decision configuration")
        self._client = client
        self._api_key = api_key
        self.model = model
        self.observation_name = observation_name
        self.timeout = timeout
        self.last_cost: float | None = None

    def for_model(self, model: str) -> OpenRouterDecisions:
        """Per-request client: `last_cost` must not be shared between searches."""
        return OpenRouterDecisions(
            self._client, self._api_key, model=model, timeout=self.timeout
        )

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

    async def _post(
        self, questions: dict[str, dict[str, object]], query: str
    ) -> httpx.Response:
        """POST; on 429 with a retry hint wait it out and retry ONCE if it fits the
        hard limit (D-128). Otherwise the 429 surfaces as `http_429`."""
        call = _CALL.get()

        async def send() -> httpx.Response:
            return await self._client.post(
                ENDPOINT,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": self.model,
                    "state": {"query": query},
                    "questions": questions,
                },
                timeout=self.timeout,
                follow_redirects=False,
            )

        response = await send()
        if response.status_code != 429:
            return response
        wait = _retry_hint_s(response)
        deadline = (
            call.deadline if call else perf_counter() + (DECISION_HARD_LIMIT_MS / 1000)
        )
        if (
            wait is None
            or wait < 0
            or wait > _RETRY_AFTER_MAX_S
            or perf_counter() + wait >= deadline
        ):
            return response
        _LOG.warning(
            "decision_retry model=%s reason=http_429 wait_s=%g", self.model, wait
        )
        await asyncio.sleep(wait)
        if call is not None:
            call.retry_after_s = max(call.retry_after_s or 0.0, wait)
        return await send()

    async def _decide(
        self, query: str, questions: dict[str, dict[str, object]]
    ) -> dict[str, float]:
        """One Decisions call; P(yes) per question id, or `DecisionUnavailable`."""
        if not questions:
            return {}
        try:
            with observation(self.observation_name, generation=True) as generation:
                generation["model"] = self.model
                generation["input"] = {
                    "state": {"query": query},
                    "questions": questions,
                }
                response = await self._post(questions, query)
                response.raise_for_status()
                payload = response.json()
                # Decisions models must not bill/emit reasoning tokens.
                usage = payload.get("usage") if isinstance(payload, dict) else None
                if isinstance(usage, dict):
                    details = usage.get("completion_tokens_details") or usage.get(
                        "output_tokens_details"
                    )
                    if isinstance(details, dict) and details.get("reasoning_tokens"):
                        raise DecisionUnavailable("reasoning_tokens")
                generation.update(provider_fields(payload))
                cost = usage.get("cost") if isinstance(usage, dict) else None
                if isinstance(cost, (int, float)) and math.isfinite(float(cost)):
                    self.last_cost = (self.last_cost or 0.0) + float(cost)
                answers = payload.get("answers") or {}
                generation["output"] = answers
        except Exception as exc:
            reason = _failure_reason(exc)
            # Reason code only: never provider text, query or chunk content.
            _LOG.warning("decision_unavailable model=%s reason=%s", self.model, reason)
            raise DecisionUnavailable(reason) from None
        scores: dict[str, float] = {}
        for key in questions:
            entry = answers.get(key) if isinstance(answers, dict) else None
            raw = entry.get("noul") if isinstance(entry, dict) else None
            if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                _LOG.warning(
                    "decision_unavailable model=%s reason=bad_answer", self.model
                )
                raise DecisionUnavailable("bad_answer")
            p_yes = float(raw)
            if not math.isfinite(p_yes):
                _LOG.warning(
                    "decision_unavailable model=%s reason=bad_answer", self.model
                )
                raise DecisionUnavailable("bad_answer")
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
            raise DecisionUnavailable("no_api_key")
        if not candidates:
            return {}
        self.last_cost = None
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
        if self.last_cost is not None and self.last_cost > DECISION_COST_BUDGET_USD:
            _LOG.warning("decision_unavailable model=%s reason=cost_budget", self.model)
            raise DecisionUnavailable("cost_budget")
        return scores


def describe_skip_reason(
    code: str | None, hard_limit_s: float = DECISION_HARD_LIMIT_MS / 1000
) -> str:
    """Human-readable (PL) reason for the UI; derived from the machine code only."""
    if code == "timeout":
        return f"przekroczony twardy limit {hard_limit_s:g} s"
    if code == "no_api_key":
        return "brak klucza API"
    if code == "http_429":
        return "limit dostawcy (HTTP 429)"
    if code and code.startswith("http_"):
        return f"błąd dostawcy (HTTP {code[5:]})"
    return {
        "network": "błąd sieci",
        "invalid_json": "niepoprawna odpowiedź dostawcy (JSON)",
        "reasoning_tokens": "model zwrócił tokeny rozumowania (niedozwolone)",
        "bad_answer": "niepełna odpowiedź dostawcy",
        "cost_budget": "przekroczony budżet kosztu",
    }.get(code or "", "błąd dostawcy")


def decision_trace(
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


def apply_decision_scores(
    fused: list[FusedCandidate],
    scores: dict[str, float],
    threshold: float = P_YES_THRESHOLD,
) -> tuple[tuple[FusedCandidate, ...], tuple[GeminiDecisionsRejectedItem, ...]]:
    survivors: list[FusedCandidate] = []
    rejected: list[GeminiDecisionsRejectedItem] = []
    for candidate in fused:
        p_yes = scores.get(candidate.chunk_id)
        if p_yes is None:
            continue
        if p_yes >= threshold:
            survivors.append(candidate)
            continue
        chunk = chunk_from_index_payload(candidate.point.payload)
        rejected.append(
            GeminiDecisionsRejectedItem(
                chunk_id=candidate.chunk_id,
                source=source_for(chunk.title, chunk.page),
                page=chunk.page,
                p_yes=p_yes,
            )
        )
    return tuple(survivors), tuple(rejected)


async def filter_with_decisions(
    client: OpenRouterDecisions | None,
    query: str,
    fused: list[FusedCandidate],
    *,
    hard_limit_s: float | None = None,
    threshold: float = P_YES_THRESHOLD,
) -> DecisionFilterResult:
    start = perf_counter()
    if client is None:
        return DecisionFilterResult(
            survivors=tuple(fused),
            rejected=(),
            scores={},
            skipped=True,
            elapsed_ms=0.0,
            skip_reason="disabled",
        )
    limit_s = (
        hard_limit_s if hard_limit_s is not None else DECISION_HARD_LIMIT_MS / 1000
    )
    call = _Call(deadline=start + limit_s)
    token = _CALL.set(call)
    try:
        scores = await asyncio.wait_for(
            client.score_candidates(query, fused), timeout=limit_s
        )
    except TimeoutError:
        _LOG.warning(
            "decision_unavailable model=%s reason=timeout hard_limit_s=%g",
            getattr(client, "model", None),
            limit_s,
        )
        elapsed = (perf_counter() - start) * 1000
        return DecisionFilterResult(
            survivors=tuple(fused),
            rejected=(),
            scores={},
            skipped=True,
            elapsed_ms=elapsed,
            skip_reason="timeout",
            soft_budget_exceeded=True,
            retry_after_s=call.retry_after_s,
        )
    except DecisionUnavailable as exc:
        elapsed = (perf_counter() - start) * 1000
        return DecisionFilterResult(
            survivors=tuple(fused),
            rejected=(),
            scores={},
            skipped=True,
            elapsed_ms=elapsed,
            skip_reason=exc.reason,
            soft_budget_exceeded=elapsed > DECISION_SOFT_BUDGET_MS,
            retry_after_s=call.retry_after_s,
        )
    finally:
        _CALL.reset(token)
    survivors, rejected = apply_decision_scores(fused, scores, threshold)
    elapsed = (perf_counter() - start) * 1000
    return DecisionFilterResult(
        survivors=survivors,
        rejected=rejected,
        scores=scores,
        skipped=False,
        elapsed_ms=elapsed,
        soft_budget_exceeded=elapsed > DECISION_SOFT_BUDGET_MS,
        retry_after_s=call.retry_after_s,
    )
