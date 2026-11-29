"""ING-02: czysta funkcja PDF → Markdown + strony + tabele (Docling, bez OCR)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class IngestTable:
    index: int
    page: int
    markdown: str


@dataclass(frozen=True, slots=True)
class IngestPdfResult:
    markdown: str
    pages: dict[int, str]
    tables: tuple[IngestTable, ...]


def ingest_pdf(pdf: Path) -> IngestPdfResult:
    from ragger_docling.convert import (
        convert_pdf,
        full_markdown,
        pages_markdown,
        tables_markdown,
    )

    document = convert_pdf(pdf)
    raw_tables = tables_markdown(document)
    tables = tuple(
        IngestTable(index=i, page=page, markdown=md)
        for i, (page, md) in enumerate(raw_tables)
    )
    return IngestPdfResult(
        markdown=full_markdown(document),
        pages=pages_markdown(document),
        tables=tables,
    )
