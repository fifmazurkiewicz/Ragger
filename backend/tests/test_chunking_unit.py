"""ING-03: testy jednostkowe chunkingu bez Doclinga i korpusu PKO."""

from __future__ import annotations

import re
from uuid import UUID

import pytest

from ragger.ingest.chunking import ChunkingError, structural_chunks
from ragger.ingest.docling import IngestPdfResult, IngestTable

DOC_ID = UUID("6f3b2c5a-7d3e-4a1b-9c8d-2e1f0a9b8c7d")
TABLE_SEP_RE = re.compile(r"^\|[\s\-:|]+\|$")


def _wide_table_markdown(rows: int) -> str:
    header = "| A | B |\n|---|---|\n"
    body = "".join(f"| r{i} | v{i} |\n" for i in range(rows))
    return header + body


def test_splits_wide_table_with_headers_on_each_part() -> None:
    row_count = 650
    table_md = _wide_table_markdown(row_count).strip()
    md = "# Title\n\n" + table_md
    ingested = IngestPdfResult(
        markdown=md,
        pages={1: md},
        tables=(
            IngestTable(
                index=0,
                page=1,
                page_end=None,
                markdown=table_md,
            ),
        ),
    )
    chunks = structural_chunks(DOC_ID, ingested, title="Doc")
    table_chunks = [c for c in chunks if c.kind == "table"]
    assert len(table_chunks) >= 2
    for part in table_chunks:
        lines = part.text.splitlines()
        assert lines[0].startswith("| A |")
        assert TABLE_SEP_RE.match(lines[1].strip())
    data_rows = sum(
        len([ln for ln in c.text.splitlines() if ln.startswith("| r")])
        for c in table_chunks
    )
    assert data_rows == row_count


def test_table_index_skips_page_zero_without_crash() -> None:
    table_only = "| X | Y |\n|---|---|\n| 1 | 2 |"
    md = f"# H\n\n{table_only}"
    ingested = IngestPdfResult(
        markdown=md,
        pages={1: md},
        tables=(IngestTable(index=0, page=1, page_end=None, markdown=table_only),),
    )
    chunks = structural_chunks(DOC_ID, ingested)
    assert any(c.kind == "table" for c in chunks)


def test_pipe_line_without_separator_is_text_not_table() -> None:
    line = "| not table"
    md = f"# Doc\n\n{line}\n\nBody text long enough for page."
    ingested = IngestPdfResult(
        markdown=md,
        pages={1: line, 2: "Body text long enough for page."},
        tables=(),
    )
    chunks = structural_chunks(DOC_ID, ingested, title="Doc")
    assert all(c.kind == "text" for c in chunks)
    assert any("| not table" in c.text for c in chunks)


def test_docling_single_line_heading_with_inline_table() -> None:
    md = "## # Instrukcja testowa | Kolumna A | Kolumna B | | wartosc-1 | wartosc-2 |"
    ingested = IngestPdfResult(markdown=md, pages={1: md}, tables=())
    chunks = structural_chunks(DOC_ID, ingested, title="ingest-ci")
    assert chunks
    assert any("wartosc-1" in c.text for c in chunks)


def test_multi_page_text_chunk_uses_start_page() -> None:
    shared = "Paragraph shared across pages here"
    pages = {
        3: f"{shared}\nOnly on page three",
        4: f"{shared}\nOnly on page four",
    }
    md = f"# T\n\n{shared}\nOnly on page four"
    ingested = IngestPdfResult(markdown=md, pages=pages, tables=())
    chunks = structural_chunks(DOC_ID, ingested, title="Doc")
    body = next(c for c in chunks if c.kind == "text" and "page four" in c.text)
    assert body.page == 3
    assert body.page_end == 4


def test_repeated_line_uses_monotonic_page_cursor() -> None:
    repeated = "Repeated footer line here"
    pages = {
        1: repeated,
        2: "Unique content on page two only",
        3: f"{repeated}\nUnique content on page three",
    }
    md = (
        "# T\n\n"
        "Unique content on page two only\n\n"
        f"{repeated}\n"
        "Unique content on page three"
    )
    ingested = IngestPdfResult(markdown=md, pages=pages, tables=())
    chunks = structural_chunks(DOC_ID, ingested, title="Doc")
    text = [c for c in chunks if c.kind == "text"]
    third = next(c for c in text if "page three" in c.text)
    assert third.page == 2
    assert third.page_end == 3


def test_explicit_title_keeps_first_heading_section() -> None:
    md = "## 1. Wstęp\n\nTreść sekcji wstęp."
    ingested = IngestPdfResult(markdown=md, pages={1: md}, tables=())
    chunks = structural_chunks(DOC_ID, ingested, title="Doc")
    assert any(c.section == "1. Wstęp" for c in chunks)


def test_sanitize_title_strips_backslash() -> None:
    md = "# Regulamin\\_X\n\nTreść dokumentu dłuższa niż dwanaście."
    ingested = IngestPdfResult(
        markdown=md,
        pages={1: "Treść dokumentu dłuższa niż dwanaście."},
        tables=(),
    )
    chunks = structural_chunks(DOC_ID, ingested)
    assert chunks[0].title == "Regulamin_X"


def test_empty_markdown_fails_with_empty_text_layer() -> None:
    ingested = IngestPdfResult(markdown="  \n", pages={}, tables=())
    with pytest.raises(ChunkingError) as exc:
        structural_chunks(DOC_ID, ingested)
    assert exc.value.code == "empty_text_layer"


def test_table_markdown_mismatch_raises() -> None:
    md = "| A |\n|---|---|\n| 1 |\n\n| B |\n|---|---|\n| 2 |\n"
    ingested = IngestPdfResult(
        markdown=md,
        pages={1: md},
        tables=(
            IngestTable(
                index=0,
                page=1,
                page_end=None,
                markdown="| A |\n|---|---|\n| 1 |",
            ),
        ),
    )
    with pytest.raises(ChunkingError) as exc:
        structural_chunks(DOC_ID, ingested, title="Doc")
    assert exc.value.code == "table_markdown_mismatch"


def test_table_page_end_propagates() -> None:
    table = "| A |\n|---|---|\n| 1 |"
    md = f"# T\n\n{table}"
    ingested = IngestPdfResult(
        markdown=md,
        pages={1: md},
        tables=(IngestTable(index=0, page=1, page_end=3, markdown=table),),
    )
    chunks = structural_chunks(DOC_ID, ingested, title="Doc")
    tables = [c for c in chunks if c.kind == "table"]
    assert tables[0].page == 1
    assert tables[0].page_end == 3


def test_running_footer_does_not_stretch_source_to_a_distant_page() -> None:
    """RG-chunk-page-provenance: stopka ze stron 1 i 5 nie daje źródła „s. 1–5”."""
    footer = "Bank S.A. stopka regulaminu"
    pages = {
        1: f"Treść pierwszej strony dokumentu\n{footer}",
        5: f"{footer}\nOpłata za prowadzenie rachunku wynosi 5 zł",
    }
    md = f"# T\n\n{footer}\nOpłata za prowadzenie rachunku wynosi 5 zł"
    chunks = structural_chunks(
        DOC_ID, IngestPdfResult(markdown=md, pages=pages, tables=()), title="Doc"
    )
    fee = next(c for c in chunks if "Opłata" in c.text)
    assert (fee.page, fee.page_end) == (5, None)


def test_chunk_without_any_match_keeps_cursor_page_and_no_range() -> None:
    md = "# T\n\nkrótko\n\nJedyna strona z tekstem dłuższym niż dwanaście."
    pages = {2: "Jedyna strona z tekstem dłuższym niż dwanaście."}
    chunks = structural_chunks(
        DOC_ID, IngestPdfResult(markdown=md, pages=pages, tables=()), title="Doc"
    )
    assert all(c.page >= 1 for c in chunks)
    assert next(c for c in chunks if "Jedyna" in c.text).page == 2
