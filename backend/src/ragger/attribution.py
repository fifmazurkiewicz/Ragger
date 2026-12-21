"""RG-answer-attribution: "Na podstawie <tytuł>, …" built from the cited sources.

Deterministic: titles come only from the sources the answer actually cites
(`AnswerPayload.sources`, i.e. the `[n]` markers of the final text), never from the LLM.
Titles are the manifest link text or a plain shortening of it (a prefix of the original,
cut at a natural boundary); nothing is invented.
"""

from __future__ import annotations

import re

from ragger.answer_llm import AnswerPayload, Attribution

PREFIX = "Na podstawie "
MAX_SOURCES = 2
MAX_TITLE = 80
_MIN_SEGMENT = 20  # a first segment like "Dział I." is too short to stand alone
_BOUNDARY = re.compile(r"(?<=\.)\s+|\s+[—–|-]\s+|:\s+")
_END = " .:;,-—–"


def short_title(title: str) -> str:
    """Titles up to 80 chars unchanged; longer ones cut to a sensible leading part."""
    title = " ".join(title.split())
    if len(title) <= MAX_TITLE:
        return title
    for match in _BOUNDARY.finditer(title):
        end = match.start()
        if end > MAX_TITLE:
            break
        if end >= _MIN_SEGMENT:
            return title[:end].rstrip(_END)
    words = title[:MAX_TITLE].rsplit(" ", 1)[0].rstrip(_END)
    return words + "…"


def _lead(text: str) -> str:
    """Lowercase the first letter so "Na podstawie X, opłata…" reads as one sentence."""
    if len(text) > 1 and text[0].isupper() and not text[1].isupper():
        return text[0].lower() + text[1:]
    return text


def attribution_items(result: AnswerPayload) -> list[Attribution]:
    seen: set[str] = set()
    items: list[Attribution] = []
    for source in sorted(result.sources, key=lambda s: s.citation):
        title = short_title(source.title)
        key = source.doc_id or title
        if not title or key in seen or any(i.title == title for i in items):
            continue
        seen.add(key)
        items.append(Attribution(title=title, url=source.source_url))
        if len(items) == MAX_SOURCES:
            break
    return items


def with_attribution(result: AnswerPayload) -> AnswerPayload:
    """Prefix a grounded answer with its source(s); refusals stay as they are."""
    if result.abstain or not result.sources or not result.text.strip():
        return result
    items = attribution_items(result)
    if not items:
        return result
    names = " i ".join(i.title for i in items)
    return result.model_copy(
        update={
            "text": f"{PREFIX}{names}, {_lead(result.text)}",
            "attribution": items,
        }
    )
