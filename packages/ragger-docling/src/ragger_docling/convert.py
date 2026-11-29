"""PDF → Docling document → Markdown (QA-23: Docling 2.154.0, domyślnie bez OCR)."""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Any

DoclingDocument = Any


@functools.cache
def document_converter(*, ocr: bool) -> Any:
    """Single converter per OCR flag keeps Docling models loaded (bench extract pattern)."""
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
    except ImportError as exc:
        raise RuntimeError(
            "Docling nie jest zainstalowany (np. uv sync --group ingest w backendzie "
            "lub uv sync --extra extract w bench)"
        ) from exc
    pipeline_options = PdfPipelineOptions(do_ocr=ocr)
    format_options = {InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
    return DocumentConverter(format_options=format_options)


def convert_pdf(pdf: Path, *, ocr: bool = False) -> DoclingDocument:
    if not pdf.is_file():
        raise FileNotFoundError(str(pdf))
    return document_converter(ocr=ocr).convert(str(pdf)).document


def full_markdown(document: DoclingDocument) -> str:
    return str(document.export_to_markdown())


def pages_markdown(document: DoclingDocument) -> dict[int, str]:
    page_nos = sorted(int(k) for k in document.pages.keys())
    return {n: str(document.export_to_markdown(page_no=n)) for n in page_nos}


def tables_markdown(document: DoclingDocument) -> list[tuple[int, str]]:
    """(page_no, markdown) per table in document order; page 0 when provenance missing."""
    out: list[tuple[int, str]] = []
    for table in document.tables:
        page_no = int(table.prov[0].page_no) if table.prov else 0
        md = table.export_to_markdown(doc=document)
        out.append((page_no, str(md)))
    return out