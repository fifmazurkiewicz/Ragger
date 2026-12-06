"""In-memory ChunkIndexer for R0 dev/tests until Qdrant adapter lands."""

from collections.abc import Sequence
from uuid import UUID

from ragger.contracts.chunks import Chunk
from ragger.contracts.index import IndexingError


class MemoryChunkIndexer:
    def __init__(self) -> None:
        self.chunks: dict[UUID, Chunk] = {}
        self._doc_searchable: dict[UUID, bool] = {}
        self.fail = False

    async def index_chunks(self, chunks: Sequence[Chunk]) -> None:
        if not chunks:
            return
        if len({c.chunk_id for c in chunks}) != len(chunks):
            raise ValueError("duplicate chunk IDs")
        if self.fail:
            raise IndexingError("index_unavailable")
        self.chunks.update((c.chunk_id, c.model_copy(deep=True)) for c in chunks)
        for c in chunks:
            self._doc_searchable.setdefault(c.doc_id, True)

    async def set_document_searchable(self, doc_id: UUID, *, searchable: bool) -> None:
        if self.fail:
            raise IndexingError("index_unavailable")
        if any(c.doc_id == doc_id for c in self.chunks.values()):
            self._doc_searchable[doc_id] = searchable

    async def delete_document_chunks(self, doc_id: UUID) -> None:
        if self.fail:
            raise IndexingError("index_unavailable")
        for chunk_id in [cid for cid, c in self.chunks.items() if c.doc_id == doc_id]:
            self.chunks.pop(chunk_id, None)
        self._doc_searchable.pop(doc_id, None)

    def get_chunk(self, chunk_id: UUID) -> Chunk | None:
        """Raw lookup; ACL is applied by the read API (same as Qdrant retrieve)."""
        chunk = self.chunks.get(chunk_id)
        if chunk is None:
            return None
        if self._doc_searchable.get(chunk.doc_id, True) is False:
            return None
        return chunk
