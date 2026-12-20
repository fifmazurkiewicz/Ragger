"""RG-EVIDENCE-RANKING: pytanie o opłatę zwraca właściwy wiersz taryfy wyżej.

Oczekiwania z karty (business): „Pytanie o opłatę zwraca właściwy wiersz taryfy”; sygnał
wymaganych pojęć ma zastąpić obejścia w SimplyBocie (FEES_SEARCH_K = szerszy top_k)."""

from __future__ import annotations

import pytest
from qdrant_client.models import ScoredPoint

from ragger.evidence import (
    EVIDENCE_WEIGHT,
    evidence_score,
    required_terms,
    wants_value,
)
from ragger.search import Retrieval, fuse

TARIFF = (
    "| Czynność | Opłata |\n|---|---|\n"
    "| Przelew na telefon BLIK | 0 zł |\n"
    "| Przelew SORBNET | 45 zł |\n"
    "| Przelew zagraniczny SEPA | 10 zł |"
)
DESCRIPTION = (
    "Konto za Zero to rachunek dla każdego. Płatności BLIK są wygodne i bezpieczne, "
    "a przelewy realizujemy szybko."
)
CARD_FEE = "| Wydanie karty | 15 zł |"


def point(identifier: str, text: str, score: float = 1.0) -> ScoredPoint:
    return ScoredPoint(id=identifier, version=0, score=score, payload={"text": text})


def order(rows) -> list[str]:
    return [r.chunk_id for r in rows]


def test_fee_question_lifts_the_tariff_row_above_a_generic_description():
    # opis jest 1., wiersz taryfy dopiero 6. w BM25
    bm25 = [point("opis", DESCRIPTION)] + [
        point(f"x{i}", "Regulamin ogólny") for i in range(4)
    ]
    bm25.append(point("taryfa", TARIFF))

    plain = order(fuse(Retrieval(bm25, [], [])))
    boosted = order(fuse(Retrieval(bm25, [], []), "Ile kosztuje przelew BLIK?"))

    assert plain.index("opis") < plain.index("taryfa")
    assert boosted.index("taryfa") < boosted.index("opis")


def test_fragment_without_the_asked_concept_is_not_lifted_by_an_unrelated_amount():
    bm25 = [point("opis", DESCRIPTION), point("karta", CARD_FEE)]

    boosted = fuse(Retrieval(bm25, [], []), "Ile kosztuje przelew BLIK?")

    assert {c.chunk_id: c.evidence for c in boosted}["karta"] == 0.0
    assert order(boosted)[0] == "opis"


def test_non_value_question_leaves_the_ranking_untouched():
    bm25 = [point("opis", DESCRIPTION), point("taryfa", TARIFF)]

    assert order(fuse(Retrieval(bm25, [], []), "Jak zmienić PIN do karty?")) == order(
        fuse(Retrieval(bm25, [], []))
    )


def test_bonus_is_bounded_and_does_not_override_a_much_better_match():
    bm25 = [point(f"a{i}", DESCRIPTION) for i in range(60)] + [point("taryfa", TARIFF)]
    plain = {c.chunk_id: c.score for c in fuse(Retrieval(bm25, [], []))}
    boosted = {
        c.chunk_id: c
        for c in fuse(Retrieval(bm25, [], []), "ile kosztuje przelew BLIK")
    }

    assert "taryfa" not in plain  # poza top-30 bez sygnału
    # a gdy jest w top-30, premia nie przekracza wagi
    assert all(
        c.score - plain.get(c.chunk_id, c.score) <= EVIDENCE_WEIGHT + 1e-12
        for c in boosted.values()
    )


def test_no_query_means_legacy_behavior_exactly():
    rows = fuse(Retrieval([point("a", TARIFF)], [point("b", DESCRIPTION)], []))

    assert all(r.evidence == 0.0 for r in rows)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Ile kosztuje przelew zagraniczny?", True),
        ("Jaka jest prowizja za wypłatę z bankomatu", True),
        ("Jaki jest limit BLIK", True),
        ("Jak zmienić PIN do karty", False),
        ("Gdzie jest najbliższy oddział", False),
    ],
)
def test_value_intent_detection(query, expected):
    assert wants_value(query) is expected


def test_row_level_coverage_requires_amount_and_concepts_on_the_same_row():
    terms = required_terms("Ile kosztuje przelew SORBNET?")

    assert evidence_score(terms, TARIFF) == 1.0  # wiersz SORBNET ma kwotę
    assert (
        evidence_score(terms, "Przelew SORBNET jest szybki.\n| Wydanie karty | 15 zł |")
        == 0.0
    )


def test_hostile_or_huge_text_is_handled_without_blowup():
    terms = required_terms("ile kosztuje przelew BLIK")

    assert (
        evidence_score(terms, "x" * 5_000_000 + "\n| BLIK | 0 zł |") == 0.0
    )  # obcięte do limitu
    assert evidence_score(terms, "") == 0.0
    assert evidence_score((), TARIFF) == 0.0
