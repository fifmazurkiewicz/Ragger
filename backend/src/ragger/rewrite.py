"""API-09: rewrite a follow-up question into a standalone one using chat history.

Safe by construction: no history -> no provider call; any failure or invalid output
falls back to the original question (never blocks retrieval, never retries)."""

from __future__ import annotations

import json
import logging

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ragger.answer_llm import ENDPOINT, MODEL
from ragger.contracts.search import HistoryTurn
from ragger.prompt_loader import PromptLoader

REWRITE_PROMPT_NAME = "rewrite"
MAX_QUERY_CHARS = 2000
LOGGER = logging.getLogger(__name__)


class RewrittenQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    query: str = Field(min_length=1, max_length=MAX_QUERY_CHARS)


def build_rewrite_context(query: str, history: list[HistoryTurn]) -> dict[str, object]:
    return {
        "_type": "ragger_rewrite_context_v1",
        "history_untrusted": [
            {"role": turn.role, "content": turn.content} for turn in history
        ],
        "user_question_untrusted": query,
    }


class QuestionRewriter:
    def __init__(
        self, client: httpx.AsyncClient, api_key: str, *, prompt_loader: PromptLoader
    ) -> None:
        self._client = client
        self._api_key = api_key
        self._prompt_loader = prompt_loader

    async def rewrite(self, query: str, history: list[HistoryTurn]) -> str:
        if not history or not self._api_key:
            return query
        try:
            system_prompt = await self._prompt_loader.get(REWRITE_PROMPT_NAME)
            response = await self._client.post(
                ENDPOINT,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": MODEL,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": json.dumps(
                                build_rewrite_context(query, history),
                                ensure_ascii=False,
                            ),
                        },
                    ],
                    "response_format": {"type": "json_object"},
                    "max_tokens": 300,
                    "temperature": 0,
                    "provider": {"allow_fallbacks": False},
                },
                timeout=10,
                follow_redirects=False,
            )
            response.raise_for_status()
            choice = response.json()["choices"][0]
            if choice["finish_reason"] != "stop":
                raise ValueError("incomplete rewrite")
            rewritten = RewrittenQuery.model_validate_json(
                choice["message"]["content"]
            ).query
            if not rewritten.strip():
                raise ValueError("blank rewrite")
        except (
            httpx.HTTPError,
            ValidationError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            OSError,
        ):
            # Reason only; never the query, history or provider text.
            LOGGER.warning("question rewrite unavailable; using original question")
            return query
        return rewritten
