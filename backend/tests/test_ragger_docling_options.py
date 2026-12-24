"""REV-01: opcja OCR w konwerterze Docling."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

pytest.importorskip("ragger_docling")

from ragger_docling.convert import convert_pdf, document_converter


@pytest.fixture(autouse=True)
def _clear_converter_cache() -> None:
    document_converter.cache_clear()


def test_convert_pdf_missing_raises() -> None:
    with pytest.raises(FileNotFoundError):
        convert_pdf(Path("/nonexistent/file.pdf"))


def test_document_converter_passes_do_ocr_to_pipeline() -> None:
    with (
        patch("docling.document_converter.DocumentConverter") as mock_dc,
        patch("docling.document_converter.PdfFormatOption") as mock_pfo,
        patch("docling.datamodel.pipeline_options.PdfPipelineOptions") as mock_ppo,
    ):
        mock_ppo.return_value = MagicMock()
        document_converter(ocr=False)
        mock_ppo.assert_called_once_with(do_ocr=False)
        mock_pfo.assert_called_once()
        mock_dc.assert_called_once()


def test_document_converter_ocr_true_for_benchmark_variant() -> None:
    with (
        patch("docling.document_converter.DocumentConverter"),
        patch("docling.document_converter.PdfFormatOption"),
        patch("docling.datamodel.pipeline_options.PdfPipelineOptions") as mock_ppo,
    ):
        document_converter(ocr=True)
        mock_ppo.assert_called_once_with(do_ocr=True)


def test_repair_broken_ocrs_only_broken_pages_in_polish() -> None:
    with (
        patch("docling.document_converter.DocumentConverter"),
        patch("docling.document_converter.PdfFormatOption"),
        patch("docling.datamodel.pipeline_options.PdfPipelineOptions") as mock_ppo,
        patch("docling.datamodel.pipeline_options.RapidOcrOptions") as mock_rapid,
    ):
        document_converter(ocr=False, repair_broken=True)
        mock_rapid.assert_called_once_with(
            lang=["iso:pl"], backend="torch", replace_broken_text_layer=True
        )
        mock_ppo.assert_called_once_with(
            do_ocr=True, ocr_options=mock_rapid.return_value
        )
