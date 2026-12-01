"""Fail-closed grounding: salient query terms must appear in retrieval evidence."""

from __future__ import annotations

import re
import unicodedata

from ragger.contracts.search import Fragment

_WORD = re.compile(r"\w+", re.UNICODE)

# Polish question/filler tokens — not product or channel identifiers.
_STOPWORDS = frozenset(
    {
        "a",
        "albo",
        "ani",
        "bez",
        "by",
        "byc",
        "czy",
        "co",
        "czyli",
        "dla",
        "do",
        "gdy",
        "i",
        "ich",
        "ile",
        "jak",
        "jaka",
        "jaki",
        "jakie",
        "jako",
        "jest",
        "juz",
        "kiedy",
        "ktora",
        "ktore",
        "ktory",
        "lub",
        "moge",
        "moj",
        "mozna",
        "na",
        "pesel",
        "nam",
        "nie",
        "no",
        "o",
        "od",
        "oraz",
        "po",
        "pod",
        "przez",
        "przy",
        "sie",
        "ta",
        "tak",
        "tam",
        "te",
        "ten",
        "to",
        "tu",
        "tylko",
        "tym",
        "w",
        "we",
        "wie",
        "wiec",
        "z",
        "za",
        "ze",
        "cena",
        "cenę",
        "cene",
        "koszt",
        "kosztuje",
        "kosztu",
        "opłata",
        "oplata",
        "opłaty",
        "oplaty",
        "opłatę",
        "oplate",
        "prowizja",
        "kwota",
        "przelew",
        "przelewu",
        "przelewy",
        "bank",
        "banku",
        "rachunek",
        "rachunku",
        "konto",
        "koncie",
        "konta",
    }
)


def normalize_term(text: str) -> str:
    """Fold case/diacritics for PL terms (blik/BLIK, ł→l)."""
    folded = unicodedata.normalize("NFKD", text.casefold().replace("ł", "l"))
    return "".join(c for c in folded if not unicodedata.combining(c))


def _terms(text: str) -> frozenset[str]:
    return frozenset(normalize_term(m.group(0)) for m in _WORD.finditer(text))


def salient_query_terms(query: str) -> frozenset[str]:
    """Content words from the question that evidence must mention."""
    return frozenset(
        t
        for t in _terms(query)
        if len(t) >= 2 and not t.isdigit() and t not in _STOPWORDS
    )


def evidence_text(fragments: list[Fragment]) -> str:
    parts: list[str] = []
    for fragment in fragments:
        parts.append(fragment.title)
        parts.append(fragment.text)
        if fragment.section:
            parts.append(fragment.section)
    return " ".join(parts)


def _evidence_tokens(raw: str) -> frozenset[str]:
    return frozenset(normalize_term(m.group(0)) for m in _WORD.finditer(raw))


def _levenshtein_at_most_one(a: str, b: str) -> bool:
    if a == b:
        return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1:
        return False
    # Ensure a is the longer or equal string for the one-edit scan.
    if la < lb:
        a, b = b, a
        la, lb = lb, la
    i = j = edits = 0
    while i < la and j < lb:
        if a[i] == b[j]:
            i += 1
            j += 1
        elif edits:
            return False
        elif la == lb:
            edits = 1
            i += 1
            j += 1
        elif la > lb:
            edits = 1
            i += 1
        else:
            edits = 1
            j += 1
    return True


def _term_grounded(term: str, haystack: str, evidence_tokens: frozenset[str]) -> bool:
    if term in haystack:
        return True
    if len(term) < 4:
        return False
    return any(_levenshtein_at_most_one(term, tok) for tok in evidence_tokens)


def missing_grounding_terms(query: str, fragments: list[Fragment]) -> frozenset[str]:
    """Terms required by the query but absent from all top fragments."""
    if not fragments:
        return frozenset()
    required = salient_query_terms(query)
    if not required:
        return frozenset()
    raw = evidence_text(fragments)
    haystack = normalize_term(raw)
    tokens = _evidence_tokens(raw)
    return frozenset(
        t for t in required if not _term_grounded(t, haystack, tokens)
    )


def grounding_requires_abstention(query: str, fragments: list[Fragment]) -> bool:
    return bool(missing_grounding_terms(query, fragments))
