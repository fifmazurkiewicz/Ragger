"""PDF → Docling document → Markdown (QA-23: Docling 2.154.0, domyślnie bez OCR)."""

from __future__ import annotations

import functools
from pathlib import Path
from typing import Any

DoclingDocument = Any


@functools.cache
def document_converter(*, ocr: bool, repair_broken: bool = False) -> Any:
    """Single converter per OCR flag keeps Docling models loaded (bench extract pattern).

    ``repair_broken`` (D-144): OCR only the pages whose text layer is broken (font glyphs
    not mapped to characters), Polish recognizer, torch backend (the image has no
    onnxruntime/tesseract). Pages with a healthy text layer keep their PDF text.
    """
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
    except ImportError as exc:
        raise RuntimeError(
            "Docling nie jest zainstalowany (np. uv sync --group ingest w backendzie "
            "lub uv sync --extra extract w bench)"
        ) from exc
    if repair_broken:
        from docling.datamodel.pipeline_options import RapidOcrOptions

        pipeline_options = PdfPipelineOptions(
            do_ocr=True,
            ocr_options=RapidOcrOptions(
                lang=["iso:pl"], backend="torch", replace_broken_text_layer=True
            ),
        )
    else:
        pipeline_options = PdfPipelineOptions(do_ocr=ocr)
    format_options = {InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options)}
    return DocumentConverter(format_options=format_options)


def convert_pdf(
    pdf: Path, *, ocr: bool = False, repair_broken: bool = False
) -> DoclingDocument:
    if not pdf.is_file():
        raise FileNotFoundError(str(pdf))
    converter = (
        document_converter(ocr=ocr, repair_broken=True)
        if repair_broken
        else document_converter(ocr=ocr)
    )
    return converter.convert(str(pdf)).document


def convert_document(path: Path) -> DoclingDocument:
    """DOCX (and other Docling-native formats): default converter, no page model."""
    if not path.is_file():
        raise FileNotFoundError(str(path))
    from docling.document_converter import DocumentConverter

    return DocumentConverter().convert(str(path)).document


def docx_tables_markdown(document: DoclingDocument) -> list[str]:
    """Markdown per table in document order (DOCX tables carry no page provenance)."""
    return [str(t.export_to_markdown(doc=document)) for t in document.tables]


def full_markdown(document: DoclingDocument) -> str:
    return str(document.export_to_markdown())


def pages_markdown(document: DoclingDocument) -> dict[int, str]:
    page_nos = sorted(int(k) for k in document.pages.keys())
    return {n: str(document.export_to_markdown(page_no=n)) for n in page_nos}


def tables_markdown(document: DoclingDocument) -> list[tuple[int, int | None, str]]:
    """(page, page_end, markdown) per table in document order."""
    out: list[tuple[int, int | None, str]] = []
    for table in document.tables:
        if table.prov:
            pages = sorted({int(p.page_no) for p in table.prov})
            valid = [p for p in pages if p >= 1]
            if valid:
                first = min(valid)
                last = max(valid)
                page_end: int | None = last if last > first else None
            else:
                raise ValueError("table has no valid page in provenance")
        else:
            raise ValueError("table has no provenance")
        md = table.export_to_markdown(doc=document)
        out.append((first, page_end, str(md)))
    return out