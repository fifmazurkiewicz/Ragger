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
        if not self._api_key.strip():
            return None
        system_prompt = await self._prompt_loader.get(PROMPT_NAME)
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
                timeout=15.0,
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
