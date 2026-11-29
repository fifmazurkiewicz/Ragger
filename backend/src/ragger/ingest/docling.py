"""ING-02: czysta funkcja PDF → Markdown + strony + tabele (Docling, bez OCR).

CPU-bound — uruchamiaj poza pętlą asyncio (np. ``asyncio.to_thread`` lub worker).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class IngestTable:
    index: int
    page: int
    page_end: int | None
    markdown: str


@dataclass(frozen=True, slots=True)
class IngestPdfResult:
    markdown: str
    pages: dict[int, str]
    tables: tuple[IngestTable, ...]


def ingest_pdf(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
    from ragger_docling.convert import (
        convert_pdf,
        full_markdown,
        pages_markdown,
        tables_markdown,
    )

    document = convert_pdf(pdf, ocr=ocr)
    raw_tables = tables_markdown(document)
    tables = tuple(
        IngestTable(index=i, page=page, page_end=page_end, markdown=md)
        for i, (page, page_end, md) in enumerate(raw_tables)
    )
    return IngestPdfResult(
        markdown=full_markdown(document),
        pages=pages_markdown(document),
        tables=tables,
    )
