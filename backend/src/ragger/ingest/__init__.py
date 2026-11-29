"""Ingest pipeline (R0): ekstrakcja PDF przed chunkowaniem i indeksem."""

from .chunking import structural_chunks
from .chunks import Chunk
from .docling import IngestPdfResult, IngestTable, ingest_pdf

__all__ = [
    "Chunk",
    "IngestPdfResult",
    "IngestTable",
    "ingest_pdf",
    "structural_chunks",
]
