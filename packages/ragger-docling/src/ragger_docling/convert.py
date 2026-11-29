"""PDF → Docling document → Markdown (QA-23: Docling 2.154.0, bez OCR)."""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Any

DoclingDocument = Any


@functools.cache
def document_converter() -> Any:
    """Single converter instance keeps Docling models loaded (bench extract pattern)."""
    try:
        from docling.document_converter import DocumentConverter
    except ImportError as exc:
        raise RuntimeError(
            "Docling nie jest zainstalowany (np. uv sync --group ingest w backendzie "
            "lub uv sync --extra extract w bench)"
        ) from exc
    return DocumentConverter()


def convert_pdf(pdf: Path) -> DoclingDocument:
    if not pdf.is_file():
        raise FileNotFoundError(str(pdf))
    return document_converter().convert(str(pdf)).document


def full_markdown(document: DoclingDocument) -> str:
    return str(document.export_to_markdown())


def pages_markdown(document: DoclingDocument) -> dict[int, str]:
    page_nos = sorted(int(k) for k in document.pages.keys())
    return {n: str(document.export_to_markdown(page_no=n)) for n in page_nos}


def tables_markdown(document: DoclingDocument) -> list[tuple[int, str]]:
    """(page_no, markdown) per table in document order."""
    out: list[tuple[int, str]] = []
    for table in document.tables:
        page_no = int(table.prov[0].page_no) if table.prov else 0
        md = table.export_to_markdown(doc=document)
        out.append((page_no, str(md)))
    return out