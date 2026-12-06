"""API-09 (thin): standalone search query from conversation history (stateless)."""

from __future__ import annotations

import json
import logging

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ragger.contracts.search import HistoryTurn
from ragger.prompt_loader import PromptLoader

_LOG = logging.getLogger(__name__)
MODEL = "google/gemini-3.8-flash"
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
PROMPT_NAME = "query_rewrite"
NORMALIZE_PROMPT_NAME = "query_normalize"
NORMALIZE_TIMEOUT_S = 5.0


class _RewriteJson(BaseModel):
    model_config = ConfigDict(extra="forbid")
    standalone_query: str = Field(min_length=1, max_length=2000)


class OpenRouterQueryRewriter:
    def __init__(
        self,
        client: httpx.AsyncClient,
        api_key: str,
        *,
        prompt_loader: PromptLoader,
    ) -> None:
        self._client = client
        self._api_key = api_key
        self._prompt_loader = prompt_loader

    async def standalone(self, query: str, history: list[HistoryTurn]) -> str | None:
        if not history:
            return None
        return await self._complete(PROMPT_NAME, query, history, timeout=15.0)

    async def normalize(self, query: str) -> str | None:
        """AG-01: single-turn rewrite (speech to text, spoken numbers, vocabulary)."""
        return await self._complete(
            NORMALIZE_PROMPT_NAME, query, [], timeout=NORMALIZE_TIMEOUT_S
        )

    async def _complete(
        self,
        prompt_name: str,
        query: str,
        history: list[HistoryTurn],
        *,
        timeout: float,
    ) -> str | None:
        if not self._api_key.strip():
            return None
        system_prompt = await self._prompt_loader.get(prompt_name)
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for turn in history:
            messages.append({"role": turn.role, "content": turn.content})
        messages.append(
            {
                "role": "user",
                "content": json.dumps(
                    {"latest_user_question_untrusted": query},
                    ensure_ascii=False,
                ),
            }
        )
        try:
            response = await self._client.post(
                ENDPOINT,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": MODEL,
                    "messages": messages,
                    "response_format": {"type": "json_object"},
                },
                timeout=timeout,
            )
            response.raise_for_status()
            payload = response.json()
            content = payload["choices"][0]["message"]["content"]
            parsed = _RewriteJson.model_validate_json(content)
            text = parsed.standalone_query.strip()
            return text or None
        except (
            httpx.HTTPError,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
            ValidationError,
        ):
            _LOG.warning("query_rewrite_unavailable")
            return None
