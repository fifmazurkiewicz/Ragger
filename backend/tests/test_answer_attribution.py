"""RG-answer-attribution: the answer opens with the sources it actually cites."""

import pytest

from ragger.answer_llm import AnswerPayload, AnswerSource
from ragger.attribution import short_title, with_attribution

URL_A = "https://www.pkobp.pl/a.pdf"


def src(n, title, doc, url=None):
    return AnswerSource(
        citation=n,
        chunk_id=f"c{n}",
        doc_id=doc,
        title=title,
        page=1,
        source_url=url,
    )


def answer(sources, text="Opłata wynosi 5 zł [1].", abstain=False):
    return AnswerPayload(text=text, abstain=abstain, sources=sources)


def test_single_source_is_named_before_the_answer():
    out = with_attribution(answer([src(1, "Tabela opłat", "d1", URL_A)]))
    assert out.text == "Na podstawie Tabela opłat, opłata wynosi 5 zł [1]."
    assert [(a.title, a.url) for a in out.attribution] == [("Tabela opłat", URL_A)]


def test_two_documents_are_joined_and_a_third_is_skipped():
    out = with_attribution(
        answer(
            [
                src(1, "A", "d1"),
                src(2, "B", "d2"),
                src(3, "C", "d3"),
            ],
            "Tak [1][2][3].",
        )
    )
    assert out.text.startswith("Na podstawie A i B, ")
    assert [a.title for a in out.attribution] == ["A", "B"]


def test_two_citations_of_the_same_document_name_it_once():
    out = with_attribution(answer([src(1, "A", "d1"), src(2, "A", "d1")]))
    assert out.text.startswith("Na podstawie A, ")
    assert len(out.attribution) == 1


def test_only_cited_sources_are_named_in_citation_order():
    out = with_attribution(answer([src(2, "Drugi", "d2"), src(1, "Pierwszy", "d1")]))
    assert out.text.startswith("Na podstawie Pierwszy i Drugi, ")


@pytest.mark.parametrize(
    "payload",
    [
        AnswerPayload(),  # "Nie wiem."
        AnswerPayload(text="Doprecyzuj pytanie.", abstain=True),
        answer([]),  # no citations
        answer([src(1, "A", "d1")], abstain=True),
    ],
)
def test_refusal_clarification_or_no_citations_get_no_attribution(payload):
    assert with_attribution(payload) == payload


def test_title_without_url_is_plain_and_acronym_start_keeps_its_case():
    out = with_attribution(answer([src(1, "A", "d1")], "PKO oferuje konto [1]."))
    assert out.text == "Na podstawie A, PKO oferuje konto [1]."
    assert out.attribution[0].url is None


def test_long_title_is_shortened_to_a_prefix_not_invented():
    long = (
        "Regulamin kart płatniczych — Tabela opłat i prowizji dla klientów "
        "indywidualnych banku"
    )
    assert short_title(long) == "Regulamin kart płatniczych"
    unbroken = (
        "Dział I. Rachunki oszczędnościowo-rozliczeniowe oraz karty debetowe "
        "w formie tradycyjnej"
    )
    got = short_title(unbroken)
    assert len(got) <= 81 and got.endswith("…") and unbroken.startswith(got[:-1])
    assert short_title("Postanowienia ogólne") == "Postanowienia ogólne"
