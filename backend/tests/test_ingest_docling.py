"""ING-02: Docling na korpusie PKO (pomija, gdy brak dany/PKOBP lub grupy ingest)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytest.importorskip("ragger_docling")

from ragger.ingest import ingest_pdf

REPO_ROOT = Path(__file__).resolve().parents[2]


def _corpus_root() -> Path:
    if env := os.environ.get("RAGGER_CORPUS_DIR"):
        return Path(env)
    candidates = (
        REPO_ROOT / "dane" / "PKOBP",
        REPO_ROOT.parent.parent / "dane" / "PKOBP",
    )
    for root in candidates:
        if (root / "toip" / "01-postanowienia-ogolne.pdf").is_file():
            return root
    return candidates[0]


CORPUS_ROOT = _corpus_root()

TOIP = CORPUS_ROOT / "toip"
TABL = CORPUS_ROOT / "oprocentowanie"
KONTO_ZERO = (
    "02-dzial-i-rachunki-oszczednosciowo-rozliczeniowe-oraz-karty-debetowe-w-f.pdf"
)
PKO_PDFS = (
    TOIP / "01-postanowienia-ogolne.pdf",
    TOIP / KONTO_ZERO,
    TABL / "12-tabela-nr-7-wartosc-parametrow-zmiennosci.pdf",
)

corpus_available = all(p.is_file() for p in PKO_PDFS)
pytestmark = pytest.mark.skipif(
    not corpus_available,
    reason="brak dane/PKOBP (poza gitem)",
)


@pytest.mark.parametrize("pdf", PKO_PDFS, ids=[p.stem for p in PKO_PDFS])
def test_ingest_pdf_markdown_structure(pdf: Path) -> None:
    result = ingest_pdf(pdf)
    assert result.markdown.strip()
    assert "##" in result.markdown or "#" in result.markdown
    assert result.pages
    assert all(text.strip() for text in result.pages.values())
    assert set(result.pages) == set(range(1, len(result.pages) + 1))


def test_ingest_pdf_tables_on_pko_table_doc() -> None:
    pdf = PKO_PDFS[1]
    result = ingest_pdf(pdf)
    assert len(result.tables) >= 5
    assert all(t.markdown.strip() for t in result.tables)
    assert all(t.page >= 1 for t in result.tables)
    assert "|" in result.tables[0].markdown


def test_ingest_pdf_pko_postanowienia_heading() -> None:
    result = ingest_pdf(PKO_PDFS[0])
    assert "Postanowienia ogólne" in result.markdown
