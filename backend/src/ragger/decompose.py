"""RT-04: bounded decomposition, wired into /v1/answer for class decompose.

Invalid output or provider failure falls back to the original question; no retries.
"""

from __future__ import annotations

import json
import logging

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ragger.answer_llm import ENDPOINT, MODEL
from ragger.langfuse_trace import observation, usage_fields
from ragger.prompt_loader import PromptLoader

DECOMPOSE_PROMPT_NAME = "decompose"
MAX_SUBQUESTIONS = 3
MAX_SUBQUESTION_CHARS = 500
LOGGER = logging.getLogger(__name__)


class DecomposedQuestions(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    questions: list[str] = Field(min_length=1)


def build_decompose_context(query: str) -> dict[str, object]:
    return {"_type": "ragger_decompose_context_v1", "user_question_untrusted": query}


def _clean(parts: list[str]) -> list[str]:
    """Strip, drop blanks and case-insensitive duplicates; reject over-long or >3."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for part in parts:
        text = part.strip()
        if not text:
            continue
        if len(text) > MAX_SUBQUESTION_CHARS:
            raise ValueError("sub-question too long")
        if text.casefold() in seen:
            continue
        seen.add(text.casefold())
        cleaned.append(text)
    if not cleaned or len(cleaned) > MAX_SUBQUESTIONS:
        raise ValueError("invalid number of sub-questions")
    return cleaned


class QuestionDecomposer:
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

    async def decompose(self, query: str) -> list[str]:
        """1..3 sub-questions; `[query]` whenever decomposition is not possible."""
        if not self._api_key:
            return [query]
        try:
            system_prompt = await self._prompt_loader.get(DECOMPOSE_PROMPT_NAME)
            messages = [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": json.dumps(
                        build_decompose_context(query), ensure_ascii=False
                    ),
                },
            ]
            with observation("decompose", generation=True) as generation:
                generation["model"] = MODEL
                generation["input"] = messages
                response = await self._client.post(
                    ENDPOINT,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={
                        "model": MODEL,
                        "messages": messages,
                        "response_format": {"type": "json_object"},
                        "max_tokens": 400,
                        "temperature": 0,
                        "provider": {"allow_fallbacks": False},
                    },
                    timeout=10,
                    follow_redirects=False,
                )
                response.raise_for_status()
                payload = response.json()
                generation.update(usage_fields(payload))
                generation["output"] = payload.get("choices")
            choice = payload["choices"][0]
            if choice["finish_reason"] != "stop":
                raise ValueError("incomplete decomposition")
            parsed = DecomposedQuestions.model_validate_json(
                choice["message"]["content"]
            )
            return _clean(parsed.questions)
        except (
            httpx.HTTPError,
            ValidationError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            OSError,
        ):
            # Reason only; never the question, sub-questions or provider text.
            LOGGER.warning("question decomposition unavailable; not decomposing")
            return [query]
