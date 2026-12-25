# ruff: noqa: E501
"""D-148: wywołania LLM przez OpenRouter dla sesji analizy (JSON, koszt z `usage.cost`)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from ragger.analyze_reindex.estimate import price

_LOG = logging.getLogger(__name__)
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"


class LLMError(Exception):
    """Dostawca niedostępny albo odpowiedź nie jest poprawnym JSON-em."""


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
        last: Exception | None = None
        for _attempt in range(2):  # 1 retry na wywołanie (docs/proposals §3.5)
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
                response.raise_for_status()
                payload = response.json()
                data = json.loads(payload["choices"][0]["message"]["content"])
                if not isinstance(data, dict):
                    raise ValueError("not an object")
                usage = (
                    payload.get("usage")
                    if isinstance(payload.get("usage"), dict)
                    else {}
                )
                return LLMResult(data=data, cost_usd=_cost(model, usage), usage=usage)
            except (
                httpx.HTTPError,
                KeyError,
                IndexError,
                TypeError,
                ValueError,
            ) as exc:
                last = exc
                _LOG.warning("analyze_reindex_llm_failed")
        raise LLMError("llm_unavailable") from last


def _cost(model: str, usage: dict[str, Any]) -> float:
    cost = usage.get("cost")
    if isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost >= 0:
        return float(cost)
    # Brak kosztu od dostawcy: liczymy z tokenów po cenniku (nieznany model = drogo).
    p_in, p_out = price(model)
    tin = usage.get("prompt_tokens") or 0
    tout = usage.get("completion_tokens") or 0
    return (float(tin) * p_in + float(tout) * p_out) / 1e6
