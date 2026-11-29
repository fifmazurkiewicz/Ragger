"""D-113/116: ranking and ACL through real Qdrant, no paid providers."""

import asyncio
from uuid import uuid4

import httpx
import pytest
from qdrant_client import AsyncQdrantClient
from test_bm25 import tokenizer
from test_embeddings import response
from test_qdrant import chunk, vectors

from ragger.bm25 import PolishBM25
from ragger.embeddings import OpenRouterEmbeddings
from ragger.qdrant import ChunkVectors, Principal, QdrantIndex, Scope
from ragger.search import SearchPipeline


@pytest.mark.integration
@pytest.mark.parametrize("degraded", [False, True])
def test_top50_acl_and_embedding_fallback(server_url, tmp_path, degraded):
    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        name = "test_" + uuid4().hex
        index = QdrantIndex(client, collection_name=name)
        bm25 = PolishBM25(tmp_path / "terms", nlp=tokenizer())
        sparse = bm25.document("text")
        own = [chunk() for _ in range(60)]
        shared = chunk("bob", ("team-a",))
        foreign = [chunk("mallory", ("team-b",)) for _ in range(70)]

        async def supplied(items):
            return {
                c.chunk_id: ChunkVectors(dense=vectors().dense, sparse=sparse)
                for c in items
            }

        index.vector_provider = supplied
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(200, json=response(["text"]))
            )
        ) as http:
            pipeline = SearchPipeline(
                index, bm25, OpenRouterEmbeddings(http, "" if degraded else "fake")
            )
            try:
                await index.provision()
                await index.index_chunks(foreign + own + [shared])
                lists = await pipeline.retrieve(
                    "text", Principal(owner_id="alice", group_ids=("team-a",))
                )
                allowed = {str(c.chunk_id) for c in own + [shared]}
                assert len(lists.bm25) == 50
                assert {str(p.id) for p in lists.bm25} <= allowed
                assert len(lists.knn) == (0 if degraded else 50)
                assert {str(p.id) for p in lists.knn} <= allowed
                assert lists.degraded == (["embedding_unavailable"] if degraded else [])
                empty = await pipeline.retrieve(
                    "text",
                    Principal(owner_id="alice", group_ids=()),
                    Scope(doc_ids=(foreign[0].doc_id,)),
                )
                assert empty.bm25 == empty.knn == []
                with pytest.raises(PermissionError):
                    await pipeline.retrieve("text", None)
            finally:
                await client.delete_collection(name)
                await client.close()

    asyncio.run(scenario())
