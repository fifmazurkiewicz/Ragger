"""Phase J agent steps (opt-in): AG-02 sufficiency judge, AG-03 grounding check.

Both use the Gemini Decisions `noul` question (D-140). Failures are soft: the
caller keeps the pre-agent result (D-126)."""

from __future__ import annotations

import re
from typing import Protocol

from ragger.answer_llm import AnswerPayload, AnswerSource, GroundingReport
from ragger.contracts.search import Fragment
from ragger.decisions import P_YES_THRESHOLD, DecisionUnavailable

MAX_STEPS = 3
MAX_SENTENCES = 12
JUDGE_FRAGMENTS = 5
FRAGMENT_CHARS = 700
CANONICAL_REFUSAL = "Nie wiem."


class Judge(Protocol):
    async def judge(self, query: str, prompts: dict[str, str]) -> dict[str, float]: ...


def _excerpt(text: str) -> str:
    return text[:FRAGMENT_CHARS]


async def judge_sufficiency(
    judge: Judge | None, query: str, texts: list[str]
) -> float | None:
    """P(yes) that the top hits together answer the query; None = unavailable."""
    if judge is None or not texts:
        return None
    excerpts = "\n\n".join(
        f"[{i}] {_excerpt(t)}" for i, t in enumerate(texts[:JUDGE_FRAGMENTS], 1)
    )
    prompt = (
        f"Pytanie użytkownika: {query}\n\nFragmenty dokumentów:\n{excerpts}\n\n"
        "Czy te fragmenty łącznie zawierają informacje wystarczające, "
        "aby w pełni odpowiedzieć na pytanie?"
    )
    try:
        return (await judge.judge(query, {"sufficiency": prompt}))["sufficiency"]
    except (DecisionUnavailable, KeyError):
        return None


_CITATION = re.compile(r"\s*\[(\d+(?:\s*,\s*\d+)*)\]")
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")


_MARKER_ONLY = re.compile(r"^(?:\s|\d{1,2}[.)]|\[\d+(?:\s*,\s*\d+)*\])*$")


_LEAD_CITATION = re.compile(r"\[\d+(?:\s*,\s*\d+)*\]\s*")


def split_sentences(text: str) -> list[str]:
    out: list[str] = []
    prefix = ""  # a bare list marker ("1.") belongs to the next sentence
    for part in (p.strip() for p in _SENTENCE.split(text)):
        if not part:
            continue
        lead = _LEAD_CITATION.match(part)
        if out and lead:  # "Zdanie. [1] Następne": the citation ends the previous one
            out[-1] = f"{out[-1]} {lead.group(0).strip()}"
            part = part[lead.end() :]
            if not part:
                continue
        if _MARKER_ONLY.match(part):
            prefix = f"{prefix} {part}".strip()
            continue
        out.append(f"{prefix} {part}".strip())
        prefix = ""
    return out


def _cited(sentence: str) -> list[int]:
    return [int(n) for m in _CITATION.finditer(sentence) for n in m.group(1).split(",")]


async def verify_grounding(
    judge: Judge | None, query: str, result: AnswerPayload, fragments: list[Fragment]
) -> AnswerPayload:
    """AG-03: drop sentences without support in the cited (else all) fragments.

    Everything unsupported -> canonical "Nie wiem.". Judge unavailable -> the answer
    is kept unchanged and flagged `grounding_skipped`."""
    if judge is None or result.abstain or not result.sources:
        return result
    sentences = split_sentences(result.text)
    if not sentences:
        return result
    if len(sentences) > MAX_SENTENCES:  # bounded cost: skip instead of a long chain
        return result.model_copy(
            update={"degraded": [*result.degraded, "grounding_skipped"]}
        )
    prompts: dict[str, str] = {}
    for i, sentence in enumerate(sentences):
        refs = [n for n in _cited(sentence) if 1 <= n <= len(fragments)]
        pool = [fragments[n - 1] for n in refs] or fragments[:JUDGE_FRAGMENTS]
        excerpts = "\n\n".join(_excerpt(f.text) for f in pool)
        prompts[str(i)] = (
            f"Fragmenty dokumentów:\n{excerpts}\n\nZdanie odpowiedzi: "
            f"{_CITATION.sub('', sentence)}\n\n"
            "Czy to zdanie wynika wyłącznie z podanych fragmentów?"
        )
    try:
        scores = await judge.judge(query, prompts)
    except DecisionUnavailable:
        return result.model_copy(
            update={"degraded": [*result.degraded, "grounding_skipped"]}
        )
    kept = [s for i, s in enumerate(sentences) if scores[str(i)] >= P_YES_THRESHOLD]
    removed = [s for i, s in enumerate(sentences) if scores[str(i)] < P_YES_THRESHOLD]
    report = GroundingReport(
        checked=len(sentences), removed=[_CITATION.sub("", s) for s in removed]
    )
    if not removed:
        return result.model_copy(update={"grounding": report})
    if not kept:
        return AnswerPayload(timings_ms=result.timings_ms, grounding=report)
    text = " ".join(kept)
    cited = {n for n in _cited(text)}
    # Kept sentences without [n]: they were verified against all fragments.
    sources: list[AnswerSource] = (
        [s for s in result.sources if s.citation in cited] if cited else result.sources
    )
    return result.model_copy(
        update={"text": text, "sources": sources, "grounding": report}
    )
