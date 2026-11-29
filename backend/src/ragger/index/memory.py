"""In-memory ChunkIndexer for R0 dev/tests until Qdrant adapter lands."""

from collections.abc import Sequence
from uuid import UUID

from ragger.contracts.chunks import Chunk
from ragger.contracts.index import IndexingError


class MemoryChunkIndexer:
    def __init__(self) -> None:
        self.chunks: dict[UUID, Chunk] = {}
        self.fail = False

    async def index_chunks(self, chunks: Sequence[Chunk]) -> None:
        if not chunks:
            return
        if len({c.chunk_id for c in chunks}) != len(chunks):
            raise ValueError("duplicate chunk IDs")
        if self.fail:
            raise IndexingError("index_unavailable")
        self.chunks.update((c.chunk_id, c.model_copy(deep=True)) for c in chunks)
