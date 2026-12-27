"""One bounded OpenRouter answer call over authorized search fragments."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from time import perf_counter
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from ragger.contracts.search import Fragment
from ragger.langfuse_trace import observation, provider_fields
from ragger.prompt_loader import PromptLoader

MODEL = "google/gemini-3.8-flash"
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"
ANSWER_PROMPT_NAME = "answer"
# F3: short spoken answer (1–2 sentences); same JSON/citation contract.
VOICE_PROMPT_NAME = "answer_voice"
# Gemini 3.8 Flash has mandatory reasoning (default medium). Reasoning tokens share
# max_tokens with the visible answer; medium + 1000 often yields finish_reason=length
# and empty content → false "Nie wiem." despite retrieval hits.
MAX_TOKENS = 4000
REASONING = {"effort": "low"}
CANONICAL_REFUSAL = "Nie wiem."
# Titles are slugs/filenames (untrusted); a long one must not crowd out excerpts.
TITLE_MAX = 200

# ING-06: a hostile document can make the model emit a markdown image or link whose URL
# carries data out (the client fetches it when rendering). The one exception is the
# document-title link of the "Na podstawie …" attribution: a markdown link whose URL is
# exactly the `source_url` of a fragment given to the model (see `neutralize_links`).
_SCHEME = r"(?:[A-Za-z][A-Za-z0-9+.\-]*:|//|www\.)"
_MD_IMAGE = re.compile(rf"!\[[^\]]*\]\(\s*{_SCHEME}[^)]*\)")
_MD_LINK = re.compile(rf"\[([^\]]*)\]\(\s*({_SCHEME}[^)]*)\)")
_HTML_IMG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)


def _is_canonical_refusal(text: str) -> bool:
    return text.strip().casefold() == CANONICAL_REFUSAL.casefold()


def neutralize_links(text: str, allowed_urls: frozenset[str] = frozenset()) -> str:
    """Drop markdown/HTML images; reduce `[label](scheme:...)` to its label.

    A link survives only when its URL is exactly one of `allowed_urls` (the manifest
    `source_url` of the fragments the model saw), so a document cannot smuggle in
    another address.

    `[1]` citations survive, also when the model glued a URL to them. Plain text and
    parentheses after a citation, e.g. `[1](zob. tabela)`, are left alone."""
    text = _HTML_IMG.sub("", _MD_IMAGE.sub("", text))
    return _MD_LINK.sub(
        lambda m: (
            m.group(0)
            if m.group(2).strip() in allowed_urls and m.group(1).strip()
            else (f"[{m.group(1)}]" if m.group(1).isdigit() else m.group(1))
        ),
        text,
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


def delta_content(choice: dict[str, object]) -> str:
    delta = choice.get("delta")
    if isinstance(delta, dict):
        piece = delta.get("content")
        if isinstance(piece, str):
            return piece
    message = choice.get("message")
    if isinstance(message, dict):
        return _message_content(message)
    return ""


def _incremental_json_string_value(raw: str, field: str) -> str | None:
    """Best-effort decode of a JSON object's string field from partial content."""
    marker = f'"{field}"'
    start = raw.find(marker)
    if start < 0:
        return None
    i = start + len(marker)
    while i < len(raw) and raw[i] in " \t\n\r:":
        i += 1
    if i >= len(raw) or raw[i] != '"':
        return None
    i += 1
    chars: list[str] = []
    while i < len(raw):
        ch = raw[i]
        if ch == '"':
            return "".join(chars)
        if ch == "\\":
            if i + 1 >= len(raw):
                return "".join(chars)
            nxt = raw[i + 1]
            if nxt == "n":
                chars.append("\n")
            elif nxt == "r":
                chars.append("\r")
            elif nxt == "t":
                chars.append("\t")
            elif nxt == '"':
                chars.append('"')
            elif nxt == "\\":
                chars.append("\\")
            elif nxt == "/":
                chars.append("/")
            elif nxt == "u" and i + 5 < len(raw):
                try:
                    chars.append(chr(int(raw[i + 2 : i + 6], 16)))
                    i += 4
                except ValueError:
                    chars.append(nxt)
            else:
                chars.append(nxt)
            i += 2
            continue
        chars.append(ch)
        i += 1
    return "".join(chars)


_ABSTAIN_TRUE = re.compile(r'"abstain"\s*:\s*true', re.IGNORECASE)


def _token_delta_from_json_content(
    content_buf: str, emitted_len: int
) -> tuple[str, int]:
    """Prefer visible answer `text`; fall back to raw JSON content delta."""
    if _ABSTAIN_TRUE.search(content_buf):
        return "", emitted_len
    visible = _incremental_json_string_value(content_buf, "text")
    if visible is not None and len(visible) > emitted_len:
        return visible[emitted_len:], len(visible)
    if emitted_len == 0 and content_buf and not _ABSTAIN_TRUE.search(content_buf):
        return content_buf, len(content_buf)
    return "", emitted_len


class GeneratedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1, max_length=8000)
    abstain: bool


class AnswerSource(BaseModel):
    citation: int
    chunk_id: str
    doc_id: str
    title: str
    page: int | None
    # RG-CITATION-SCHEMA: same structured citation fields as a search Fragment.
    page_end: int | None = None
    section: str | None = None
    content_hash: str | None = None
    source_url: str | None = None


class GroundingReport(BaseModel):
    """AG-03: sentences checked and the unsupported ones that were removed."""

    checked: int
    removed: list[str] = Field(default_factory=list)


class AnswerPayload(BaseModel):
    text: str = "Nie wiem."
    abstain: bool = True
    stub: bool = False
    sources: list[AnswerSource] = Field(default_factory=list)
    degraded: list[
        Literal[
            "answer_unavailable",
            "answer_invalid",
            "answer_timeout",
            "grounding_skipped",
        ]
    ] = Field(default_factory=list)
    grounding: GroundingReport | None = None
    # Generation wall times (ms); API may add `gemini_decisions` and `total_ms`.
    timings_ms: dict[str, float] = Field(default_factory=dict)


@dataclass(frozen=True)
class AnswerToken:
    text: str


@dataclass(frozen=True)
class AnswerComplete:
    payload: AnswerPayload


AnswerStreamEvent = AnswerToken | AnswerComplete


_CITATION = re.compile(r"\s*\[\d+(?:\s*,\s*\d+)*\]")
# Amounts the clarifying question must not carry (abstain has no sources).
_AMOUNT = re.compile(
    r"\d(?:[\d\s]*\d)?(?:[.,]\d+)?\s*"
    r"(?:zł|złotych|pln|eur|euro|usd|chf|gbp|%|proc\.|procent)",
    re.IGNORECASE,
)
# G3: the voice prompt spells amounts out ("cztery złote i 99 groszy"); a number
# word right before a currency/percent is an amount too. "w złotych czy w euro?"
# (currency without a number) stays a valid question.
_NUMBER_WORD = (
    r"(?:zero|jed\w*|dw\w*|trz(?:y|ech|ysta|yna\w*|ydzie\w*)|czter\w*|pię\w*|sześ\w*"
    r"|siedem\w*|siedm\w*|osiem\w*|osiemn\w*|dziewię\w*|dziesię\w*|sto|stu|tysi\w*"
    r"|pół\w*|\d+(?:[.,]\d+)?)"
)
_SPOKEN_AMOUNT = re.compile(
    rf"\b{_NUMBER_WORD}(?:\s+(?:i\s+)?{_NUMBER_WORD})*\s+"
    r"(?:złot\w*|grosz\w*|euro|dolar\w*|frank\w*|funt\w*|procent\w*)",
    re.IGNORECASE,
)


def _has_amount(text: str) -> bool:
    return bool(_AMOUNT.search(text) or _SPOKEN_AMOUNT.search(text))


# Sentence ends (also before a closing quote/bracket), but not after common Polish
# abbreviations; newlines and spaced dashes also separate clauses.
_PART_BREAK = re.compile(
    r"(?:(?<=[.!?])|(?<=[.!?][”\"»)\]]))"
    r"(?<!\bnp\.)(?<!\br\.)(?<!\bnr\.)(?<!\btzw\.)(?<!\bok\.)(?<!\bzob\.)"
    r"(?<!\btj\.)(?<!\bm\.in\.)\s+|\s*\n+\s*|\s+[—–]\s+",
    re.IGNORECASE,
)


def clarification_only(text: str) -> str:
    """G2: a clarifying turn is only the question, never rates with citations.

    The model often asks "which card?" and lists amounts with `[n]` in the same
    abstaining turn, where the server attaches no sources. Drop every clause with
    an amount or citation; keep the rest only if a question survives, otherwise
    fall back to the safe refusal."""
    if not _CITATION.search(text) and not _has_amount(text):
        return text
    kept = [
        part.strip()
        for part in _PART_BREAK.split(text)
        if part.strip() and not _CITATION.search(part) and not _has_amount(part)
    ]
    if not any("?" in part for part in kept):
        return CANONICAL_REFUSAL
    result = " ".join(kept)
    return result[0].upper() + result[1:]


def llm_fragment_entry(index: int, fragment: Fragment) -> dict[str, object]:
    """API-10: chunk text plus document title and optional parent section; no
    neighbor chunks. G2: the title often names the product (e.g. a tariff table
    for one account) when the chunk itself does not."""
    entry: dict[str, object] = {
        "id": index,
        "document_title_untrusted": fragment.title[:TITLE_MAX],
        "excerpt_untrusted": fragment.text,
    }
    if fragment.section:
        entry["parent_section_untrusted"] = fragment.section
    if fragment.source_url:
        # Link target for the title in the answer's attribution; copied verbatim.
        entry["document_source_url"] = fragment.source_url
    return entry


def build_llm_context(query: str, fragments: list[Fragment]) -> dict[str, object]:
    return {
        "_type": "ragger_retrieval_context_v1",
        "user_question_untrusted": query,
        "document_excerpts_untrusted": [
            llm_fragment_entry(i, fragment) for i, fragment in enumerate(fragments, 1)
        ],
    }


def _payload_from_content(
    content: str,
    finish_reason: str | None,
    selected: list[Fragment],
    timings: dict[str, float],
) -> AnswerPayload:
    if not content.strip():
        return AnswerPayload(degraded=["answer_invalid"], timings_ms=timings)
    if finish_reason is not None and finish_reason not in ("stop", "length"):
        return AnswerPayload(degraded=["answer_invalid"], timings_ms=timings)
    allowed = frozenset(f.source_url for f in selected if f.source_url)
    try:
        answer = GeneratedAnswer.model_validate_json(content)
        if _is_canonical_refusal(answer.text):
            # G2: "Nie wiem." flagged abstain=false is a refusal, not a broken answer.
            return AnswerPayload(timings_ms=timings)
        if answer.abstain:
            text = clarification_only(neutralize_links(answer.text, allowed))
            if text and not _is_canonical_refusal(text):
                return AnswerPayload(text=text, abstain=True, timings_ms=timings)
            return AnswerPayload(timings_ms=timings)
        citations = sorted({int(n) for n in re.findall(r"\[(\d+)\]", answer.text)})
        if not citations or any(n < 1 or n > len(selected) for n in citations):
            raise ValueError("invalid citations")
    except (ValueError, json.JSONDecodeError):
        return AnswerPayload(degraded=["answer_invalid"], timings_ms=timings)
    text = neutralize_links(answer.text, allowed)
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
                page_end=selected[n - 1].page_end,
                section=selected[n - 1].section,
                content_hash=selected[n - 1].content_hash,
                source_url=selected[n - 1].source_url,
            )
            for n in citations
        ],
        timings_ms=timings,
    )


def _request_body(
    system_prompt: str, query: str, selected: list[Fragment]
) -> dict[str, object]:
    user_context = json.dumps(
        build_llm_context(query, selected),
        ensure_ascii=False,
    )
    return {
        "model": MODEL,
        "stream": True,
        "stream_options": {"include_usage": True},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_context},
        ],
        "response_format": {"type": "json_object"},
        "max_tokens": MAX_TOKENS,
        "temperature": 0,
        "reasoning": REASONING,
        "provider": {"allow_fallbacks": False},
    }


async def iter_sse_data(response: httpx.Response) -> AsyncIterator[dict[str, object]]:
    async for line in response.aiter_lines():
        if not line.startswith("data:"):
            continue
        payload = line.removeprefix("data:").strip()
        if payload == "[DONE]":
            break
        if not payload:
            continue
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            yield parsed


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

    async def generate(
        self,
        query: str,
        fragments: list[Fragment],
        *,
        prompt_name: str = ANSWER_PROMPT_NAME,
    ) -> AnswerPayload:
        result = AnswerPayload()
        async for event in self.generate_stream(
            query, fragments, prompt_name=prompt_name
        ):
            if isinstance(event, AnswerComplete):
                result = event.payload
        return result

    async def generate_stream(
        self,
        query: str,
        fragments: list[Fragment],
        *,
        prompt_name: str = ANSWER_PROMPT_NAME,
    ) -> AsyncIterator[AnswerStreamEvent]:
        if not fragments:
            yield AnswerComplete(AnswerPayload())
            return
        if not self._api_key:
            yield AnswerComplete(AnswerPayload(degraded=["answer_unavailable"]))
            return
        selected = fragments[:5]
        # Shielded: a voice deadline must not cancel the first (Langfuse) fetch
        # before the loader caches it, or every later voice turn would time out.
        prompt = await asyncio.shield(self._prompt_loader.resolve(prompt_name))
        started = perf_counter()
        content_buf = ""
        finish_reason: str | None = None
        first_provider_byte: float | None = None
        # D-151: model send -> first content token (streamed responses only).
        first_token: dict[str, float] = {}
        text_emitted_len = 0
        try:
            with observation("llm", generation=True) as fields:
                fields["model"] = MODEL
                fields["metadata"] = {
                    "candidate_count": len(selected),
                    "top_id": selected[0].chunk_id,
                    "top_score": selected[0].score,
                    "prompt_name": prompt_name,
                    "prompt_source": prompt.source,
                    "prompt_version": prompt.version,
                    "prompt_label": prompt.label,
                }
                if prompt.source == "langfuse" and isinstance(prompt.version, int):
                    fields.update(promptName=prompt_name, promptVersion=prompt.version)
                request_body = _request_body(prompt.text, query, selected)
                fields["input"] = request_body["messages"]
                sent = perf_counter()
                async with self._client.stream(
                    "POST",
                    ENDPOINT,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json=request_body,
                    timeout=15,
                    follow_redirects=False,
                ) as response:
                    response.raise_for_status()
                    media = (response.headers.get("content-type") or "").lower()
                    if "text/event-stream" in media:
                        async for packet in iter_sse_data(response):
                            fields.update(provider_fields(packet))
                            if first_provider_byte is None:
                                first_provider_byte = (perf_counter() - started) * 1000
                            raw_choices = packet.get("choices")
                            choices = (
                                raw_choices if isinstance(raw_choices, list) else []
                            )
                            for choice in choices:
                                if not isinstance(choice, dict):
                                    continue
                                reason = choice.get("finish_reason")
                                if isinstance(reason, str):
                                    finish_reason = reason
                                piece = delta_content(choice)
                                if not piece:
                                    continue
                                if not first_token:
                                    ttft = (perf_counter() - sent) * 1000
                                    first_token["generation_ttft"] = ttft
                                    fields["metadata"]["generation_ttft"] = round(
                                        ttft, 1
                                    )
                                content_buf += piece
                                fields["output"] = content_buf
                                delta, text_emitted_len = (
                                    _token_delta_from_json_content(
                                        content_buf, text_emitted_len
                                    )
                                )
                                if delta:
                                    yield AnswerToken(delta)
                    else:
                        body = await response.aread()
                        if body and first_provider_byte is None:
                            first_provider_byte = (perf_counter() - started) * 1000
                        payload = json.loads(body)
                        fields.update(provider_fields(payload))
                        choices = payload.get("choices", [])
                        if not choices:
                            raise ValueError("missing choices")
                        choice = choices[0]
                        content_buf = _message_content(choice["message"])
                        fields["output"] = content_buf
                        finish_reason = choice.get("finish_reason")
                        if isinstance(finish_reason, str) and content_buf:
                            delta, text_emitted_len = _token_delta_from_json_content(
                                content_buf, text_emitted_len
                            )
                            if delta:
                                yield AnswerToken(delta)
        except httpx.HTTPError:
            elapsed = (perf_counter() - started) * 1000
            yield AnswerComplete(
                AnswerPayload(
                    degraded=["answer_unavailable"],
                    timings_ms={
                        "ttft_ms": elapsed,
                        "ttlt_ms": elapsed,
                        **first_token,
                    },
                )
            )
            return
        except (ValueError, KeyError, IndexError, TypeError, json.JSONDecodeError):
            elapsed = (perf_counter() - started) * 1000
            yield AnswerComplete(
                AnswerPayload(
                    degraded=["answer_invalid"],
                    timings_ms={
                        "ttft_ms": elapsed,
                        "ttlt_ms": elapsed,
                        **first_token,
                    },
                )
            )
            return
        ttlt_ms = (perf_counter() - started) * 1000
        ttft_ms = first_provider_byte if first_provider_byte is not None else ttlt_ms
        timings = {"ttlt_ms": ttlt_ms, "ttft_ms": ttft_ms, **first_token}
        yield AnswerComplete(
            _payload_from_content(content_buf, finish_reason, selected, timings)
        )
