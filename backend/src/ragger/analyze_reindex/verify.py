# ruff: noqa: E501
"""D-148: deterministyczna weryfikacja pozycji przeglądu (bez LLM).

Liczby i daty z pozycji muszą wystąpić literalnie (po normalizacji zapisu) w tekście źródłowym,
cytaty muszą być jego podciągiem, a strona istnieć w dokumencie. Wynik jest widoczny w przeglądzie.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

_NUMBER = re.compile(r"\d+(?:[ \u00a0\u202f]\d{3})*(?:[.,]\d+)?")
_SPACES = re.compile(r"\s+")


def normalize_number(raw: str) -> str:
    """`1 234,50` / `1234.50` / `1234,5` → `1234.5`."""
    value = re.sub(r"[ \u00a0\u202f]", "", raw).replace(",", ".")
    if "." in value:
        value = value.rstrip("0").rstrip(".")
    return value


# Numeracja wypunktowań i kroków („1. ”, „2) ”, „Krok 3”) nie jest wartością do sprawdzenia.
_LIST_MARKER = re.compile(r"(?m)^[ \t>]*(?:[-*+][ \t]+)?\d{1,3}[.)][ \t]+")
_STEP_LABEL = re.compile(r"(?i)\b(?:krok|etap|punkt|pkt)\.?[ \t]*\d{1,3}\b")


def numbers_in(text: str) -> set[str]:
    text = _STEP_LABEL.sub(" ", _LIST_MARKER.sub("", text))
    return {normalize_number(m) for m in _NUMBER.findall(text)}


_PROCESS = re.compile(
    r"(?i)\b(?:plan\w*\b.{0,40}\bzatwierdz|zatwierdz\w*\b.{0,40}\bplan|odpowied\w*\s+(?:człowieka|użytkownika)"
    r"|decyzj\w*\s+(?:człowieka|użytkownika)|sesj\w+\s+porządkowania|porządkowania\b.{0,30}\bnie\b)"
)


def is_process_note(text: str, source_text: str) -> bool:
    """Pozycja o przebiegu sesji (plan, zatwierdzenia, brak decyzji), a nie o treści źródła."""
    return bool(_PROCESS.search(text)) and not _PROCESS.search(source_text)


def derive_title(text: str, limit: int = 80) -> str:
    """Zapasowy tytuł: pierwsza treściwa linia bez znaczników markdown/tabeli i numeracji."""
    for line in text.splitlines():
        t = re.sub(r"^[\s>#*+|-]*(?:\d{1,3}[.)]\s+)?", "", line)
        t = re.sub(r"[|*_`]+", " ", t)
        t = collapse(t).strip(" :-")
        if len(t) >= 3 and not set(t) <= set("-: |"):
            return t if len(t) <= limit else t[: limit - 1].rstrip() + "…"
    return "Fragment dokumentu"


def recover_chunk_ids(
    text: str, quotes: Iterable[str], chunks: Iterable[Any]
) -> list[str]:
    """Gdy generator nie podał (poprawnych) chunk_ids: wskaż fragmenty zawierające cytaty lub tekst pozycji."""
    flat = collapse(text)
    quotes_flat = [collapse(q) for q in quotes if q.strip()]
    words = set(re.findall(r"\w{3,}", flat.lower()))
    by_quote, by_overlap = [], []
    for c in chunks:
        ct = collapse(c.text)
        if any(q in ct for q in quotes_flat) or (flat and (flat in ct or ct in flat)):
            by_quote.append(str(c.chunk_id))
        elif words:
            cw = set(re.findall(r"\w{3,}", ct.lower()))
            if len(words & cw) / len(words) >= 0.8:
                by_overlap.append(str(c.chunk_id))
    return by_quote or by_overlap[:1]


def collapse(text: str) -> str:
    return _SPACES.sub(" ", text).strip()


def check_item(
    *,
    text: str,
    quotes: Iterable[str],
    source_text: str,
    page: int | None,
    source_pages: set[int],
    chunks_known: bool,
) -> list[dict[str, Any]]:
    """Lista kontroli w formacie `VerificationCheck` (docs/api/analyze-reindex.openapi.yaml)."""
    checks: list[dict[str, Any]] = []
    source_numbers = numbers_in(source_text)
    missing = sorted(n for n in numbers_in(text) if n not in source_numbers)
    if missing:
        for value in missing:
            checks.append(
                {
                    "check": "number_in_source",
                    "result": "fail",
                    "flag": "number_not_in_source",
                    "value": value,
                    "detail": f"liczba {value} nie występuje w źródle",
                }
            )
    else:
        checks.append(
            {
                "check": "number_in_source",
                "result": "pass",
                "flag": None,
                "value": None,
                "detail": "wszystkie liczby występują w źródle",
            }
        )
    flat_source = collapse(source_text)
    bad_quotes = [q for q in quotes if collapse(q) not in flat_source]
    if bad_quotes:
        checks.append(
            {
                "check": "quote_verbatim",
                "result": "fail",
                "flag": "quote_not_verbatim",
                "value": bad_quotes[0][:200],
                "detail": f"{len(bad_quotes)} cytat(ów) nie jest dosłowny",
            }
        )
    else:
        checks.append(
            {
                "check": "quote_verbatim",
                "result": "pass",
                "flag": None,
                "value": None,
                "detail": "cytaty dosłowne",
            }
        )
    page_ok = chunks_known and (
        page is None or not source_pages or page in source_pages
    )
    checks.append(
        {
            "check": "page_exists",
            "result": "pass" if page_ok else "fail",
            "flag": None if page_ok else "page_missing",
            "value": None,
            "detail": "strona istnieje w źródle"
            if page_ok
            else "brak strony albo fragmentu źródłowego",
        }
    )
    return checks


def judge_check(verdict: str | None, model: str | None) -> dict[str, Any]:
    if verdict is None:
        return {
            "check": "judge",
            "result": "skipped",
            "flag": None,
            "value": None,
            "detail": "sędzia nie został uruchomiony",
        }
    if verdict == "supported":
        return {
            "check": "judge",
            "result": "pass",
            "flag": None,
            "value": None,
            "detail": f"zgodne ze źródłem ({model})",
        }
    flag = "judge_partial" if verdict == "partial" else "judge_unsupported"
    return {
        "check": "judge",
        "result": "fail",
        "flag": flag,
        "value": None,
        "detail": f"sędzia ({model}): {verdict}",
    }


def build_verification(
    checks: list[dict[str, Any]], verdict: str | None, model: str | None
) -> dict[str, Any]:
    flagged = any(c["result"] == "fail" for c in checks)
    return {
        "status": "flagged" if flagged else "verified",
        "checks": checks,
        "judge_verdict": verdict,
        "judge_model": model,
    }


def with_stale_judge(verification: dict[str, Any]) -> dict[str, Any]:
    """Po ręcznej edycji werdykt sędziego LLM jest nieaktualny (`stale`), liczą się kontrole deterministyczne."""
    checks = [
        {
            **c,
            "result": "stale",
            "flag": None,
            "detail": "tekst edytowany ręcznie — werdykt nieaktualny",
        }
        if c["check"] == "judge" and c["result"] != "skipped"
        else c
        for c in verification["checks"]
    ]
    return {**verification, "checks": checks, "judge_verdict": None}


def recompute_status(verification: dict[str, Any]) -> dict[str, Any]:
    flagged = any(c["result"] == "fail" for c in verification["checks"])
    return {**verification, "status": "flagged" if flagged else "verified"}
