"""RG-EVIDENCE-RANKING: sygnał „fragment zawiera potrzebną wartość”.

Pytanie o opłatę/cenę wymaga fragmentu z kwotą przy właściwych pojęciach (np. wiersz
tabeli „przelew BLIK | 0 zł”), a nie ogólnego opisu produktu. Sygnał jest mały i
ograniczony: dodaje do wyniku RRF co najwyżej `EVIDENCE_WEIGHT`, więc przesuwa fragment
z wartością w górę, ale nie zastępuje BM25/kNN, filtra decyzji ani rerankingu.
Brak intencji wartości = brak zmian. Tylko liczby; nic nie jest logowane ani wysyłane
do dostawców.
"""

from __future__ import annotations

import re
import unicodedata

EVIDENCE_WEIGHT = 0.008  # ~ różnica RRF między rangą 1 a ~25 (k=60)
MAX_TEXT_CHARS = 20_000  # ogranicza koszt na jednym fragmencie

_VALUE_INTENT = re.compile(
    r"\b(ile|koszt\w*|kosztuj\w*|cena|cen\w*|oplat\w*|prowizj\w*|oprocentowan\w*|"
    r"limit\w*|stawk\w*|taryf\w*|platn\w*|placi\w*)\b"
)
# kwota lub stawka w tekście: 5 zł, 12,50 PLN, 0,5%, „bezpłatnie”
_VALUE = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:zl|pln|eur|usd|%)|bezplat\w*|bez oplat\w*|\b0\b\s*\|"
)
_STOP = frozenset(
    "ile jest jak jaki jaka jakie czy mozna moge czym gdzie przy oraz dla sie nie tak"
    " lub albo ktory kosztuje koszt oplata oplaty cena prowizja platnosc".split()
)


def _fold(text: str) -> str:
    text = text.casefold().replace("ł", "l")
    return "".join(
        c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)
    )


def wants_value(query: str) -> bool:
    return bool(_VALUE_INTENT.search(_fold(query)))


def required_terms(query: str) -> tuple[str, ...]:
    """Pojęcia, które wiersz z wartością musi nieść (rdzenie 5-znakowe: odmiana)."""
    terms = {
        word[:5]
        for word in re.findall(r"[a-z0-9]{3,}", _fold(query))
        if word not in _STOP and not word.isdigit()
    }
    return tuple(sorted(terms))


def evidence_score(terms: tuple[str, ...], text: str) -> float:
    """0..1: najlepszy wiersz, który ma kwotę, jako ułamek pokrytych pojęć zapytania."""
    if not terms or not text:
        return 0.0
    best = 0.0
    for line in _fold(text[:MAX_TEXT_CHARS]).splitlines():
        if not _VALUE.search(line):
            continue
        covered = sum(1 for term in terms if term in line)
        best = max(best, covered / len(terms))
    return best
