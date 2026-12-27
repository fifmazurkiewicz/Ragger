"""API-09 (thin): standalone search query from conversation history (stateless)."""

from __future__ import annotations

import asyncio
import json
import logging
from contextvars import ContextVar
from time import perf_counter
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ragger.answer_llm import delta_content, iter_sse_data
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
# Ms from sending the last rewrite call to its first content token; None when the
# provider did not stream. A ContextVar: the rewriter is shared between requests.
FIRST_TOKEN_MS: ContextVar[float | None] = ContextVar("rewrite_ttft", default=None)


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
        FIRST_TOKEN_MS.set(None)
        try:
            with observation("query_rewrite_llm", generation=True) as generation:
                generation["model"] = model
                generation["input"] = messages
                # Streamed only to measure the first token. The total deadline
                # keeps `timeout` a limit of the whole call, not of each chunk.
                async with asyncio.timeout(timeout):
                    content = await self._stream(
                        {
                            "model": model,
                            **(extra or {}),
                            "messages": messages,
                            "response_format": {"type": "json_object"},
                            "stream": True,
                            "stream_options": {"include_usage": True},
                        },
                        timeout,
                        generation,
                    )
                generation["output"] = content
            parsed = _RewriteJson.model_validate_json(content)
            text = restore_protected(query, parsed.standalone_query.strip())
            return text or None
        except (
            TimeoutError,
            httpx.HTTPError,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
            ValidationError,
        ):
            _LOG.warning("query_rewrite_unavailable")
            return None

    async def _stream(
        self, body: dict[str, object], timeout: float, generation: dict[str, Any]
    ) -> str:
        sent = perf_counter()
        async with self._client.stream(
            "POST",
            ENDPOINT,
            headers={"Authorization": f"Bearer {self._api_key}"},
            json=body,
            timeout=timeout,
        ) as response:
            response.raise_for_status()
            media = (response.headers.get("content-type") or "").lower()
            if "text/event-stream" not in media:
                payload = json.loads(await response.aread())
                generation.update(usage_fields(payload))
                return str(payload["choices"][0]["message"]["content"])
            content = ""
            async for packet in iter_sse_data(response):
                generation.update(usage_fields(packet))
                choices = packet.get("choices")
                for choice in choices if isinstance(choices, list) else []:
                    piece = delta_content(choice) if isinstance(choice, dict) else ""
                    if not piece:
                        continue
                    if not content:
                        ttft = (perf_counter() - sent) * 1000
                        FIRST_TOKEN_MS.set(ttft)
                        generation["metadata"] = {"rewrite_ttft": round(ttft, 1)}
                    content += piece
            return content
