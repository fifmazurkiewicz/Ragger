# ruff: noqa: E501
"""D-148: wywołania LLM przez OpenRouter dla sesji analizy (JSON, koszt z `usage.cost`)."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from ragger.analyze_reindex.estimate import price

_LOG = logging.getLogger(__name__)
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
MAX_TOKENS_CAP = 16000
MAX_ATTEMPTS = 3  # D-numer w docs/vision.md: ponawianie błędów przejściowych
BACKOFF_S = (2.0, 6.0)


class LLMError(Exception):
    """Dostawca niedostępny albo odpowiedź nie jest poprawnym JSON-em.

    `kind` (np. `http_429`, `timeout`, `bad_json`, `provider_error`) i `status`
    wskazują przyczynę; nigdy nie zawierają kluczy ani nagłówków.
    """

    def __init__(
        self,
        code: str,
        *,
        kind: str = "unknown",
        status: int | None = None,
        provider_code: str | None = None,
        elapsed_s: float | None = None,
    ) -> None:
        super().__init__(code)
        self.kind, self.status, self.provider_code = kind, status, provider_code
        self.elapsed_s = elapsed_s

    def summary(self) -> str:
        parts = [f"kind={self.kind}"]
        if self.status is not None:
            parts.append(f"http={self.status}")
        if self.provider_code:
            parts.append(f"provider_code={self.provider_code}")
        if self.elapsed_s is not None:
            parts.append(f"elapsed_s={self.elapsed_s:.1f}")
        return " ".join(parts)


@dataclass(frozen=True)
class LLMResult:
    data: dict[str, Any]
    cost_usd: float
    usage: dict[str, Any]


class JsonLLM(Protocol):
    async def complete_json(
        self, *, model: str, system: str, user: str, max_tokens: int = 4000
    ) -> LLMResult: ...


class OpenRouterJson:
    def __init__(self, client: httpx.AsyncClient, api_key: str) -> None:
        self._client = client
        self._api_key = api_key

    async def complete_json(
        self, *, model: str, system: str, user: str, max_tokens: int = 4000
    ) -> LLMResult:
        if not self._api_key.strip():
            raise LLMError("llm_unavailable")
        last: LLMError | None = None
        budget = max_tokens
        for attempt in range(MAX_ATTEMPTS):
            if attempt:
                await asyncio.sleep(BACKOFF_S[min(attempt - 1, len(BACKOFF_S) - 1)])
            started = time.monotonic()
            try:
                return await self._once(model, system, user, budget)
            except LLMError as exc:
                exc.elapsed_s = time.monotonic() - started
                last = exc
                _LOG.warning(
                    "analyze_reindex_llm_failed model=%s attempt=%d/%d %s",
                    model,
                    attempt + 1,
                    MAX_ATTEMPTS,
                    exc.summary(),
                )
                if exc.kind == "truncated":
                    # Modele z „myśleniem” zużywają max_tokens na rozumowanie: powtórka z 2x budżetem.
                    budget = min(budget * 2, MAX_TOKENS_CAP)
                elif not _retryable(exc):
                    break
        assert last is not None
        raise last

    async def _once(
        self, model: str, system: str, user: str, max_tokens: int
    ) -> LLMResult:
        try:
            response = await self._client.post(
                ENDPOINT,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "response_format": {"type": "json_object"},
                    "max_tokens": max_tokens,
                    "usage": {"include": True},
                },
                timeout=120.0,
            )
        except httpx.TimeoutException as exc:
            raise LLMError("llm_unavailable", kind="timeout") from exc
        except httpx.HTTPError as exc:
            raise LLMError(
                "llm_unavailable", kind=f"transport_{type(exc).__name__}"
            ) from exc
        if response.status_code >= 400:
            raise LLMError(
                "llm_unavailable",
                kind=f"http_{response.status_code}",
                status=response.status_code,
                provider_code=_provider_code(response),
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise LLMError("llm_unavailable", kind="bad_json") from exc
        if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
            raise LLMError(  # OpenRouter bywa 200 z błędem dostawcy w treści
                "llm_unavailable",
                kind="provider_error",
                status=response.status_code,
                provider_code=_code_str(payload["error"].get("code")),
            )
        try:
            choice = payload["choices"][0]
            data = json.loads(choice["message"]["content"])
            if not isinstance(data, dict):
                raise ValueError("not an object")
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            finish = _code_str(
                payload.get("choices", [{}])[0].get("finish_reason")
                if isinstance(payload, dict)
                and isinstance(payload.get("choices"), list)
                and payload["choices"]
                and isinstance(payload["choices"][0], dict)
                else None
            )
            kind = "truncated" if finish == "length" else "bad_json"
            raise LLMError("llm_unavailable", kind=kind, provider_code=finish) from exc
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        return LLMResult(data=data, cost_usd=_cost(model, usage), usage=usage)


def _retryable(exc: LLMError) -> bool:
    if exc.kind in ("timeout", "provider_error", "bad_json"):
        return True
    if exc.kind.startswith("transport_"):
        return True
    return exc.status is not None and (exc.status == 429 or exc.status >= 500)


def _code_str(value: object) -> str | None:
    return str(value)[:40] if isinstance(value, (str, int)) else None


def _provider_code(response: httpx.Response) -> str | None:
    try:
        body = response.json()
        err = body.get("error") if isinstance(body, dict) else None
        return _code_str(err.get("code")) if isinstance(err, dict) else None
    except ValueError:
        return None


def _cost(model: str, usage: dict[str, Any]) -> float:
    cost = usage.get("cost")
    if isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost >= 0:
        return float(cost)
    # Brak kosztu od dostawcy: liczymy z tokenów po cenniku (nieznany model = drogo).
    p_in, p_out = price(model)
    tin = usage.get("prompt_tokens") or 0
    tout = usage.get("completion_tokens") or 0
    return (float(tin) * p_in + float(tout) * p_out) / 1e6
