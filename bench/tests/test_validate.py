"""Golden set validator (risks G1, G2, G3, G5)."""

from __future__ import annotations

from typing import Any

import pytest

from ragger_bench.cli import main
from ragger_bench.normalize import contains_quote
from ragger_bench.validate import Report, validate_cases

from .conftest import ING_P1, ING_P2, Corpus, abstain_case, lookup_case


def messages(report: Report) -> str:
    return " | ".join(f"{w}: {m}" for w, m in report.errors)


def run(corpus: Corpus, *cases: dict[str, Any], schema_only: bool = False) -> Report:
    return validate_cases(list(cases), corpus.refs, None if schema_only else corpus.pages)


# --- G2: normalization ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("page", "quote"),
    [
        # quote spanning two table cells of Docling markdown
        (ING_P1, "Wypłata gotówki z bankomatu za granicą 3% wartości, min. 10 zł"),
        # word hyphenated across a line break in the PDF
        (ING_P2, "rozpatruje ją w terminie 15 dni roboczych"),
        # case, non-breaking space, typographic quotes and dashes
        ("Opłata za „Kartę Visa” – 5 zł", 'opłata za "kartę visa" - 5 zł'),
    ],
)
def test_quote_matches_despite_pdf_formatting(page: str, quote: str) -> None:
    assert contains_quote(page, quote)


@pytest.mark.parametrize(
    "quote",
    [
        "Wypłata gotówki z bankomatu za granicą 4% wartości",  # changed number
        "Wypłata gotówki z bankomatów za granicą",  # changed inflection (no lemmas, D-107)
        "   ",
    ],
)
def test_quote_with_changed_content_does_not_match(quote: str) -> None:
    assert not contains_quote(ING_P1, quote)


# --- G1: quote must be on the stated page -------------------------------------------------


def test_valid_cases_pass(corpus: Corpus) -> None:
    report = run(corpus, lookup_case(), abstain_case())
    assert report.ok, messages(report)
    assert report.checked == 2


def test_quote_present_only_on_another_page_is_rejected(corpus: Corpus) -> None:
    case = lookup_case(expected_evidence=[{"doc": "ing-toip", "page": 2, "quote": "Wydanie karty"}])
    report = run(corpus, case)
    assert "cytat nie występuje na stronie 2" in messages(report)


def test_hallucinated_quote_is_rejected(corpus: Corpus) -> None:
    case = lookup_case(
        expected_evidence=[{"doc": "ing-toip", "page": 1, "quote": "Opłata za wypłatę BLIK 7 zł"}]
    )
    assert not run(corpus, case).ok


@pytest.mark.parametrize(
    ("evidence", "expected"),
    [
        ({"doc": "pekao-toip", "page": 1, "quote": "Wydanie karty"}, "nie istnieje w manifeście"),
        ({"doc": "ing-toip", "page": 9, "quote": "Wydanie karty"}, "strona 9 > liczba stron 3"),
    ],
)
def test_evidence_outside_corpus_is_rejected(
    corpus: Corpus, evidence: dict[str, Any], expected: str
) -> None:
    assert expected in messages(run(corpus, lookup_case(expected_evidence=[evidence])))


def test_document_can_be_referenced_by_file_name(corpus: Corpus) -> None:
    case = lookup_case(
        expected_evidence=[{"doc": "pdf/ing-toip.pdf", "page": 1, "quote": "Zastrzeżenie karty"}]
    )
    assert run(corpus, case).ok


def test_missing_page_cache_is_reported_not_passed(corpus: Corpus) -> None:
    (corpus.paths.pages_dir / "ing-toip.json").unlink()
    assert "uruchom extract" in messages(run(corpus, lookup_case()))


def test_schema_only_skips_quote_but_keeps_manifest_rules(corpus: Corpus) -> None:
    hallucinated = lookup_case(
        expected_evidence=[{"doc": "ing-toip", "page": 1, "quote": "nie ma tego w PDF"}]
    )
    unknown_doc = lookup_case(
        id="x-002",
        query="Inne pytanie o kartę?",
        expected_evidence=[{"doc": "nope", "page": 1, "quote": "nie ma tego w PDF"}],
    )
    report = run(corpus, hallucinated, unknown_doc, schema_only=True)
    assert [w for w, _ in report.errors] == ["x-002"]


# --- G3: duplicates ----------------------------------------------------------------------


def test_duplicate_id_is_rejected(corpus: Corpus) -> None:
    report = run(corpus, lookup_case(), lookup_case(query="Zupełnie inne pytanie o kartę?"))
    assert "zduplikowane id" in messages(report)


def test_same_question_twice_is_rejected(corpus: Corpus) -> None:
    second = lookup_case(
        id="fees-atm-abroad-002",
        query="  ILE kosztuje wypłata z bankomatu za granicą kartą debetową w ING? ",
    )
    assert "to samo pytanie" in messages(run(corpus, lookup_case(), second))


# --- G5: case consistency ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        (abstain_case(expected_facts=["coś"]), "must_abstain nie może mieć"),
        (abstain_case(kind="prose"), "must_abstain: true wymaga kind: abstain"),
        (lookup_case(kind="abstain"), "must_abstain: true wymaga kind: abstain"),
        (lookup_case(expected_facts=[]), "brak expected_facts"),
        (lookup_case(expected_evidence=[]), "brak expected_evidence"),
        (lookup_case(kind="multi_hop"), "multi_hop wymaga co najmniej 2 dowodów"),
        (lookup_case(kind="comparison"), "comparison wymaga dowodów z co najmniej 2"),
        (lookup_case(query_class="lookup"), "query_class"),
        (lookup_case(id="Fees ATM"), "id"),
        (lookup_case(extra_field=1), "extra_field"),
    ],
)
def test_inconsistent_case_is_rejected(corpus: Corpus, case: dict[str, Any], expected: str) -> None:
    assert expected in messages(run(corpus, case))


def test_comparison_across_two_banks_passes(corpus: Corpus) -> None:
    case = lookup_case(
        kind="comparison",
        query="Gdzie taniej wypłacę gotówkę za granicą: ING czy mBank?",
        expected_evidence=[
            {"doc": "ing-toip", "page": 1, "quote": "Wypłata gotówki z bankomatu za granicą"},
            {"doc": "mbank-fid", "page": 1, "quote": "bankomatu za granicą | 2% min. 5 zł"},
        ],
    )
    report = run(corpus, case)
    assert report.ok, messages(report)


# --- CLI ---------------------------------------------------------------------------------


def test_cli_exit_code_reflects_validation(
    corpus: Corpus, capsys: pytest.CaptureFixture[str]
) -> None:
    root = str(corpus.paths.root)
    good = corpus.write_golden([lookup_case()], "good.yaml")
    bad = corpus.write_golden([lookup_case(), lookup_case()], "bad.yaml")
    assert main(["--root", root, "validate", str(good)]) == 0
    assert main(["--root", root, "validate", str(bad)]) == 1
    assert "zduplikowane id" in capsys.readouterr().out
