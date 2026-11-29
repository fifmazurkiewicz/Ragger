"""Ingest pipeline (R0): ekstrakcja PDF przed chunkowaniem i indeksem."""

from ragger.contracts.chunks import Chunk

from .chunking import structural_chunks
from .docling import IngestPdfResult, IngestTable, ingest_pdf

__all__ = [
    "Chunk",
    "IngestPdfResult",
    "IngestTable",
    "ingest_pdf",
    "structural_chunks",
]
