"""One bounded OpenRouter answer call over authorized search fragments."""

from __future__ import annotations

import json
import re
from time import perf_counter
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from ragger.contracts.search import Fragment
from ragger.prompt_loader import PromptLoader

MODEL = "google/gemini-3.8-flash"
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
ANSWER_PROMPT_NAME = "answer"
# Gemini 3.8 Flash has mandatory reasoning (default medium). Reasoning tokens share
# max_tokens with the visible answer; medium + 1000 often yields finish_reason=length
# and empty content → false "Nie wiem." despite retrieval hits.
MAX_TOKENS = 4000
REASONING = {"effort": "low"}
CANONICAL_REFUSAL = "Nie wiem."

# ING-06: a hostile document can make the model emit a markdown image or link whose URL
# carries data out (the client fetches it when rendering). Sources are attributed by the
# server, so the answer text never needs scheme-based links or images.
_SCHEME = r"(?:[A-Za-z][A-Za-z0-9+.\-]*:|//|www\.)"
_MD_IMAGE = re.compile(rf"!\[[^\]]*\]\(\s*{_SCHEME}[^)]*\)")
_MD_LINK = re.compile(rf"\[([^\]]*)\]\(\s*{_SCHEME}[^)]*\)")
_HTML_IMG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)


def _is_canonical_refusal(text: str) -> bool:
    return text.strip().casefold() == CANONICAL_REFUSAL.casefold()


def neutralize_links(text: str) -> str:
    """Drop markdown/HTML images; reduce `[label](scheme:...)` to its label.

    `[1]` citations survive, also when the model glued a URL to them. Plain text and
    parentheses after a citation, e.g. `[1](zob. tabela)`, are left alone."""
    text = _HTML_IMG.sub("", _MD_IMAGE.sub("", text))
    return _MD_LINK.sub(
        lambda m: f"[{m.group(1)}]" if m.group(1).isdigit() else m.group(1), text
    ).strip()


def _message_content(message: dict[str, object]) -> str:
    """Normalize Chat Completions `message.content` (string or text parts)."""
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
        return "".join(parts)
    return ""


class GeneratedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1, max_length=8000)
    abstain: bool


class AnswerSource(BaseModel):
    citation: int
    chunk_id: str
    doc_id: str
    title: str
    page: int


class AnswerPayload(BaseModel):
    text: str = "Nie wiem."
    abstain: bool = True
    stub: bool = False
    sources: list[AnswerSource] = Field(default_factory=list)
    degraded: list[Literal["answer_unavailable", "answer_invalid"]] = Field(
        default_factory=list
    )
    # Generation wall times (ms); API may merge search `drex` and `total_ms`.
    timings_ms: dict[str, float] = Field(default_factory=dict)


def llm_fragment_entry(index: int, fragment: Fragment) -> dict[str, object]:
    """API-10: chunk text plus optional parent section metadata; no neighbor chunks."""
    entry: dict[str, object] = {
        "id": index,
        "excerpt_untrusted": fragment.text,
    }
    if fragment.section:
        entry["parent_section_untrusted"] = fragment.section
    return entry


def build_llm_context(query: str, fragments: list[Fragment]) -> dict[str, object]:
    return {
        "_type": "ragger_retrieval_context_v1",
        "user_question_untrusted": query,
        "document_excerpts_untrusted": [
            llm_fragment_entry(i, fragment) for i, fragment in enumerate(fragments, 1)
        ],
    }


class OpenRouterAnswer:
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

    async def generate(self, query: str, fragments: list[Fragment]) -> AnswerPayload:
        if not fragments:
            return AnswerPayload()
        if not self._api_key:
            return AnswerPayload(degraded=["answer_unavailable"])
        selected = fragments[:5]
        system_prompt = await self._prompt_loader.get(ANSWER_PROMPT_NAME)
        started = perf_counter()
        try:
            async with self._client.stream(
                "POST",
                ENDPOINT,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={
                    "model": MODEL,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": json.dumps(
                                build_llm_context(query, selected),
                                ensure_ascii=False,
                            ),
                        },
                    ],
                    "response_format": {"type": "json_object"},
                    "max_tokens": MAX_TOKENS,
                    "temperature": 0,
                    "reasoning": REASONING,
                    "provider": {"allow_fallbacks": False},
                },
                timeout=15,
                follow_redirects=False,
            ) as response:
                response.raise_for_status()
                chunks: list[bytes] = []
                ttft_ms: float | None = None
                async for chunk in response.aiter_bytes():
                    if chunk and ttft_ms is None:
                        ttft_ms = (perf_counter() - started) * 1000
                    chunks.append(chunk)
                ttlt_ms = (perf_counter() - started) * 1000
                if ttft_ms is None:
                    ttft_ms = ttlt_ms
                body = b"".join(chunks)
        except httpx.HTTPError:
            elapsed = (perf_counter() - started) * 1000
            return AnswerPayload(
                degraded=["answer_unavailable"],
                timings_ms={"ttft_ms": elapsed, "ttlt_ms": elapsed},
            )
        timings = {"ttft_ms": ttft_ms, "ttlt_ms": ttlt_ms}
        try:
            payload = json.loads(body)
            choice = payload["choices"][0]
            content = _message_content(choice["message"])
            if not content.strip():
                raise ValueError("empty answer")
            # Accept "length" when the JSON body is still complete — mandatory
            # Gemini reasoning can exhaust a tight budget after a valid object.
            if choice.get("finish_reason") not in ("stop", "length"):
                raise ValueError("incomplete answer")
            answer = GeneratedAnswer.model_validate_json(content)
            if answer.abstain:
                text = neutralize_links(answer.text)
                if text and not _is_canonical_refusal(text):
                    return AnswerPayload(text=text, abstain=True, timings_ms=timings)
                return AnswerPayload(timings_ms=timings)
            citations = sorted({int(n) for n in re.findall(r"\[(\d+)\]", answer.text)})
            if not citations or any(n < 1 or n > len(selected) for n in citations):
                raise ValueError("invalid citations")
        except (ValueError, KeyError, IndexError, TypeError, json.JSONDecodeError):
            return AnswerPayload(degraded=["answer_invalid"], timings_ms=timings)
        text = neutralize_links(answer.text)
        if not text:
            return AnswerPayload(degraded=["answer_invalid"], timings_ms=timings)
        return AnswerPayload(
            text=text,
            abstain=False,
            sources=[
                AnswerSource(
                    citation=n,
                    chunk_id=selected[n - 1].chunk_id,
                    doc_id=selected[n - 1].doc_id,
                    title=selected[n - 1].title,
                    page=selected[n - 1].page,
                )
                for n in citations
            ],
            timings_ms=timings,
        )
