"""API-09 (thin): standalone search query from conversation history (stateless)."""

from __future__ import annotations

import json
import logging

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ragger.contracts.search import HistoryTurn
from ragger.langfuse_trace import observation, usage_fields
from ragger.prompt_loader import PromptLoader
from ragger.query_text import restore_protected

_LOG = logging.getLogger(__name__)
MODEL = "google/gemini-3.8-flash"
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
PROMPT_NAME = "query_rewrite"
NORMALIZE_PROMPT_NAME = "query_normalize"
REFINE_PROMPT_NAME = "query_refine"
# AG-01: measured ~0.9-1.1 s with reasoning off (gemini-3.8-flash: reasoning is
# mandatory, ~1.6 s minimal / ~4 s default). Soft: on timeout the original is used.
NORMALIZE_MODEL = "anthropic/claude-haiku-5-5"
NORMALIZE_TIMEOUT_S = 1.5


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
            NORMALIZE_PROMPT_NAME,
            query,
            [],
            timeout=NORMALIZE_TIMEOUT_S,
            model=NORMALIZE_MODEL,
            extra={"reasoning": {"enabled": False}, "max_tokens": 200},
        )

    async def refine(
        self, question: str, current: str, titles: list[str]
    ) -> str | None:
        """AG-02: another search query when the hits do not suffice (no reasoning)."""
        return await self._complete(
            REFINE_PROMPT_NAME,
            question,
            [],
            timeout=NORMALIZE_TIMEOUT_S,
            model=NORMALIZE_MODEL,
            extra={"reasoning": {"enabled": False}, "max_tokens": 200},
            context={"current_query": current, "hit_titles_untrusted": titles[:5]},
        )

    async def _complete(
        self,
        prompt_name: str,
        query: str,
        history: list[HistoryTurn],
        *,
        timeout: float,
        model: str = MODEL,
        extra: dict[str, object] | None = None,
        context: dict[str, object] | None = None,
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
                    {"latest_user_question_untrusted": query, **(context or {})},
                    ensure_ascii=False,
                ),
            }
        )
        try:
            with observation("query_rewrite_llm", generation=True) as generation:
                generation["model"] = model
                generation["input"] = messages
                response = await self._client.post(
                    ENDPOINT,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={
                        "model": model,
                        **(extra or {}),
                        "messages": messages,
                        "response_format": {"type": "json_object"},
                    },
                    timeout=timeout,
                )
                response.raise_for_status()
                payload = response.json()
                content = payload["choices"][0]["message"]["content"]
                generation.update(usage_fields(payload))
                generation["output"] = content
            parsed = _RewriteJson.model_validate_json(content)
            text = restore_protected(query, parsed.standalone_query.strip())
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
