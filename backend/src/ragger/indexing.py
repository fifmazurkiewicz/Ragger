"""ChunkIndexer adapter: chunk text → dense + sparse → confirmed Qdrant upsert."""

import asyncio
from collections.abc import Sequence
from uuid import UUID

from qdrant_client import AsyncQdrantClient

from ragger.bm25 import PolishBM25
from ragger.contracts.chunks import Chunk
from ragger.embeddings import OpenRouterEmbeddings
from ragger.qdrant import ChunkVectors, QdrantIndex


class TextChunkIndexer(QdrantIndex):
    def __init__(
        self,
        client: AsyncQdrantClient,
        embeddings: OpenRouterEmbeddings,
        bm25: PolishBM25,
    ) -> None:
        self.embeddings = embeddings
        self.bm25 = bm25
        super().__init__(
            client, vector_provider=self._vectors, dictionary_id=bm25.dictionary_id
        )

    async def _vectors(self, chunks: Sequence[Chunk]) -> dict[UUID, ChunkVectors]:
        # Fail before spending on embeddings if the local model/dictionary is broken.
        sparse = await asyncio.to_thread(
            lambda: [self.bm25.document(c.text) for c in chunks]
        )
        dense = await self.embeddings.embed_documents([c.text for c in chunks])
        return {
            c.chunk_id: ChunkVectors(dense=d, sparse=s)
            for c, d, s in zip(chunks, dense, sparse, strict=True)
        }
