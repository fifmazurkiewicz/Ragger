"""Ingest awaits visibility of every upsert; retry preserves chunk IDs.

Partial writes may survive IndexingError. No atomic document replacement in R0.
"""

from collections.abc import Sequence
from typing import Literal, Protocol

from .chunks import Chunk


class IndexingError(Exception):
    def __init__(self, code: Literal["index_unavailable", "embedding_unavailable"]):
        self.code = code
        super().__init__(code)


class ChunkIndexer(Protocol):
    async def index_chunks(self, chunks: Sequence[Chunk]) -> None:
        """Empty is no-op; duplicate IDs rejected before writing; success is visible."""
        ...
