"""ING-03: chunking strukturalny na korpusie PKO (D-24)."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from uuid import UUID

import pytest

pytest.importorskip("ragger_docling")

from ragger.ingest import Chunk, ingest_pdf, structural_chunks

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_ID = UUID("6f3b2c5a-7d3e-4a1b-9c8d-2e1f0a9b8c7d")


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

TABLE_SEP_RE = re.compile(r"^\|[\s\-:|]+\|$")


def _chunks_for(pdf: Path) -> tuple[Chunk, ...]:
    return structural_chunks(DOC_ID, ingest_pdf(pdf))


def test_postanowienia_ogolne_text_sections_and_path() -> None:
    chunks = _chunks_for(PKO_PDFS[0])
    assert chunks
    text = [c for c in chunks if c.kind == "text"]
    assert text
    assert all(c.owner_id == "local" and c.group_ids == () for c in chunks)
    assert all(
        c.content_hash == hashlib.sha256(c.text.encode()).hexdigest() for c in chunks
    )

    titled = [c for c in text if c.section is not None]
    assert titled
    assert all(c.path == f"{c.title} › {c.section}" for c in titled)
    assert any("Postanowienia ogólne" in (c.section or "") for c in text)
    assert all(c.page >= 1 for c in chunks)
    assert all(c.page_end is None or c.page_end >= c.page for c in chunks)


def test_konto_zero_tables_and_multilevel_headers() -> None:
    chunks = _chunks_for(PKO_PDFS[1])
    tables = [c for c in chunks if c.kind == "table"]
    assert len(tables) >= 5
    assert all("|" in c.text for c in tables)

    multi = [c for c in chunks if c.section and "›" in c.section]
    assert multi or any(c.section for c in chunks if c.kind == "text")

    ingested = ingest_pdf(PKO_PDFS[1])

    def prose_len(page_md: str) -> int:
        lines = [
            ln
            for ln in page_md.splitlines()
            if ln.strip()
            and not ln.strip().startswith("#")
            and not ln.strip().startswith("|")
        ]
        return len(" ".join(lines))

    blank_prose_pages = {p for p, md in ingested.pages.items() if prose_len(md) == 0}
    assert blank_prose_pages
    for page in blank_prose_pages:
        page_text = [c for c in chunks if c.kind == "text" and c.page == page]
        assert not page_text


def test_konto_zero_splits_wide_table_with_headers() -> None:
    chunks = _chunks_for(PKO_PDFS[1])
    table_chunks = [c for c in chunks if c.kind == "table"]
    max_len = max(len(c.text) for c in table_chunks)
    assert max_len <= 8000

    wide_parts = [c for c in table_chunks if "Polecenie zapłaty" in c.text]
    if len(wide_parts) >= 2:
        for part in wide_parts:
            lines = part.text.splitlines()
            assert lines[0].startswith("|")
            assert TABLE_SEP_RE.match(lines[1].strip())


def test_tabela_oprocentowania_single_table_chunk() -> None:
    chunks = _chunks_for(PKO_PDFS[2])
    tables = [c for c in chunks if c.kind == "table"]
    assert len(tables) == 1
    assert tables[0].page == 1
    assert "WIBOR" in tables[0].text


def test_chunk_ids_unique_per_document() -> None:
    for pdf in PKO_PDFS:
        chunks = _chunks_for(pdf)
        ids = [c.chunk_id for c in chunks]
        assert len(ids) == len(set(ids))
