"""Ingest pipeline (R0): ekstrakcja PDF przed chunkowaniem i indeksem."""

from ragger.contracts.chunks import Chunk

from .chunking import ChunkingError, structural_chunks
from .docling import IngestPdfResult, IngestTable, ingest_docx, ingest_pdf

__all__ = [
    "Chunk",
    "ChunkingError",
    "IngestPdfResult",
    "IngestTable",
    "ingest_docx",
    "ingest_pdf",
    "structural_chunks",
]
