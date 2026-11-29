"""Ingest pipeline (R0): ekstrakcja PDF przed chunkowaniem i indeksem."""

from .docling import IngestPdfResult, IngestTable, ingest_pdf

__all__ = ["IngestPdfResult", "IngestTable", "ingest_pdf"]
