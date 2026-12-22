"""RT-01: classify a question into retrieve / decompose / clarify / refuse.

Deterministic rules settle the obvious cases without a paid call; everything else goes
to one Decisions-API `choice` question (Gemini Decisions, D-132). The router never
blocks a real question: when it cannot decide (no key, timeout, HTTP error, refusal,
unknown label) it answers `retrieve` and says so in `source`. The gate that acts on
the class is RT-02."""

from __future__ import annotations

import asyncio
import logging
import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Literal, get_args

import httpx

from ragger.contracts.search import DEFAULT_GEMINI_DECISION_MODEL as MODEL
from ragger.decisions import ENDPOINT
from ragger.langfuse_trace import observation, provider_fields

QueryClass = Literal["retrieve", "decompose", "clarify", "refuse"]
LABELS: tuple[str, ...] = get_args(QueryClass)
ROUTER_BUDGET_SECONDS = 2.0
QUESTION_KEY = "route"
LOGGER = logging.getLogger(__name__)

CRITERIA = {
    "retrieve": "Jedno konkretne pytanie, na które odpowiedź może być w dokumentach.",
    "decompose": "Pytanie złożone z kilku niezależnych pytań albo porównanie wielu "
    "elementów, które wymaga osobnego wyszukania każdego z nich.",
    "clarify": "Pytanie zbyt ogólne, niekompletne albo niejednoznaczne; trzeba "
    "dopytać, w czym pomóc.",
    "refuse": "Rozmowa towarzyska, pozdrowienie lub prośba niezwiązana z pytaniami o "
    "dokumenty.",
}

_CHITCHAT = frozenset(
    {
        "czesc",
        "hej",
        "hejka",
        "witam",
        "dzien dobry",
        "dobry wieczor",
        "dzieki",
        "dziekuje",
        "dzieki wielkie",
        "pa",
        "do widzenia",
        "na razie",
        "ok",
        "okej",
        "super",
        "jak sie masz",
    }
)


@dataclass(frozen=True)
class RouterDecision:
    label: QueryClass
    source: Literal["rule", "model", "fallback"]
    probabilities: dict[str, float] | None = None


def _normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold().replace("ł", "l"))
    ascii_text = "".join(c for c in folded if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", ascii_text)).strip()


def rule_class(query: str) -> QueryClass | None:
    """Only the unmistakable cases; anything doubtful returns None (-> model)."""
    normalized = _normalize(query)
    if not normalized:
        return "clarify"  # punctuation only, e.g. "?"
    if normalized in _CHITCHAT:
        return "refuse"
    return None


def _fallback() -> RouterDecision:
    return RouterDecision(label="retrieve", source="fallback")


class DecisionsRouter:
    def __init__(self, client: httpx.AsyncClient, api_key: str) -> None:
        self._client = client
        self._api_key = api_key

    async def classify(self, query: str) -> RouterDecision:
        ruled = rule_class(query)
        if ruled is not None:
            return RouterDecision(label=ruled, source="rule")
        if not self._api_key:
            return _fallback()
        with observation("router-decisions", generation=True) as generation:
            generation["model"] = MODEL
            generation["input"] = {"question": query, "criteria": CRITERIA}
            try:
                response = await asyncio.wait_for(
                    self._client.post(
                        ENDPOINT,
                        headers={"Authorization": f"Bearer {self._api_key}"},
                        json={
                            "model": MODEL,
                            "state": {"question": query},
                            "questions": {
                                QUESTION_KEY: {
                                    "type": "choice",
                                    "instructions": (
                                        "Do której klasy należy pytanie użytkownika?"
                                    ),
                                    "criteria": CRITERIA,
                                }
                            },
                        },
                        timeout=ROUTER_BUDGET_SECONDS,
                        follow_redirects=False,
                    ),
                    timeout=ROUTER_BUDGET_SECONDS,
                )
                response.raise_for_status()
                data = response.json()
                generation.update(provider_fields(data))
                generation["output"] = data.get("answers")
                answer = data["answers"][QUESTION_KEY]
                if answer.get("type") != "choice":
                    raise ValueError("not a choice answer")
                label = answer["choice"]
                if label not in LABELS:
                    raise ValueError("unknown label")
                probabilities = _probabilities(answer.get("probabilities"))
            except (
                httpx.HTTPError,
                TimeoutError,
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
            ):
                # Reason only; never the question or provider text.
                generation["level"] = "WARNING"
                LOGGER.warning("router unavailable; routing as retrieve")
                return _fallback()
            return RouterDecision(
                label=label, source="model", probabilities=probabilities
            )


def _probabilities(raw: object) -> dict[str, float] | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("invalid probabilities")
    result: dict[str, float] = {}
    for key, value in raw.items():
        if key not in LABELS or isinstance(value, bool):
            raise ValueError("invalid probabilities")
        number = float(value)
        if not math.isfinite(number) or not 0.0 <= number <= 1.0:
            raise ValueError("invalid probabilities")
        result[key] = number
    return result
