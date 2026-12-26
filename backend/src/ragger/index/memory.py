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
        # D-148: warstwa analizy: chunk_id -> (chunk, analysis_id, hidden).
        self.analysis: dict[UUID, tuple[Chunk, str, bool]] = {}
        self.hidden_default: set[UUID] = set()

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

    async def index_analysis_chunks(
        self, chunks: Sequence[Chunk], *, analysis_id: str, metadata: object = None
    ) -> None:
        if self.fail:
            raise IndexingError("index_unavailable")
        for c in chunks:
            self.analysis[c.chunk_id] = (c, analysis_id, True)

    async def set_chunks_hidden(
        self, chunk_ids: Sequence[UUID], *, hidden: bool
    ) -> None:
        if self.fail:
            raise IndexingError("index_unavailable")
        for cid in chunk_ids:
            if cid in self.analysis:
                c, a, _ = self.analysis[cid]
                self.analysis[cid] = (c, a, hidden)
            elif hidden:
                self.hidden_default.add(cid)
            else:
                self.hidden_default.discard(cid)

    async def delete_chunks(self, chunk_ids: Sequence[UUID]) -> None:
        for cid in chunk_ids:
            self.analysis.pop(cid, None)

    async def delete_analysis(self, analysis_id: str) -> None:
        for cid in [k for k, v in self.analysis.items() if v[1] == analysis_id]:
            self.analysis.pop(cid)

    async def list_chunks_for_document(
        self, doc_id: UUID, *, layer: str = "active"
    ) -> list[Chunk]:
        items = [c for c in self.chunks.values() if c.doc_id == doc_id]
        if layer == "active":
            items = [c for c in items if c.chunk_id not in self.hidden_default]
            items += [
                c
                for c, _a, hidden in self.analysis.values()
                if c.doc_id == doc_id and not hidden
            ]
        return sorted(items, key=lambda c: (c.page or 0, str(c.chunk_id)))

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
        for cid in [k for k, v in self.analysis.items() if v[0].doc_id == doc_id]:
            self.analysis.pop(cid)  # like Qdrant: the doc_id filter drops the layer too
        self._doc_searchable.pop(doc_id, None)

    async def set_document_groups(self, doc_id: UUID, group_ids: Sequence[str]) -> None:
        if self.fail:
            raise IndexingError("index_unavailable")
        groups = tuple(sorted(set(group_ids)))
        for cid, c in self.chunks.items():
            if c.doc_id == doc_id:
                self.chunks[cid] = c.model_copy(update={"group_ids": groups})

    def get_chunk(self, chunk_id: UUID) -> Chunk | None:
        """Raw lookup; ACL is applied by the read API (same as Qdrant retrieve)."""
        chunk = self.chunks.get(chunk_id)
        if chunk is None:
            return None
        if self._doc_searchable.get(chunk.doc_id, True) is False:
            return None
        return chunk
