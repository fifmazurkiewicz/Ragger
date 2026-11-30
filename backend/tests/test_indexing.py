import asyncio
import json

import httpx
import pytest
from qdrant_client import AsyncQdrantClient
from test_bm25 import tokenizer
from test_embeddings import response
from test_qdrant import chunk

from ragger.bm25 import PolishBM25
from ragger.contracts.index import IndexingError
from ragger.embeddings import OpenRouterEmbeddings
from ragger.indexing import TextChunkIndexer


@pytest.mark.parametrize("failure", [False, True])
def test_text_to_both_vectors_visible_retry_and_safe_failure(tmp_path, failure):
    stored = {}
    requests = []

    def handle(request):
        requests.append(request)
        if request.url.host == "openrouter.ai":
            if failure:
                return httpx.Response(503, text="private provider error")
            return httpx.Response(
                200, json=response(json.loads(request.content)["input"])
            )
        body = json.loads(request.content)
        if request.method == "PUT":
            for point in body["points"]:
                stored[point["id"]] = point
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "time": 0,
                    "result": {"operation_id": 1, "status": "completed"},
                },
            )
        return httpx.Response(
            200,
            json={
                "status": "ok",
                "time": 0,
                "result": [stored[i] for i in body["ids"] if i in stored],
            },
        )

    async def run():
        transport = httpx.MockTransport(handle)
        async with httpx.AsyncClient(transport=transport) as http:
            client = AsyncQdrantClient(
                url="http://qdrant.test", transport=transport, check_compatibility=False
            )
            index = TextChunkIndexer(
                client,
                OpenRouterEmbeddings(http, "fake"),
                PolishBM25(tmp_path / "terms", nlp=tokenizer()),
            )
            try:
                await index.index_chunks([])
                c = chunk()
                with pytest.raises(ValueError, match="duplicate"):
                    await index.index_chunks([c, c])
                with pytest.raises(IndexingError, match="index_unavailable"):
                    await index.index_chunks([c])
                assert requests == []
                index.ready = True
                if failure:
                    with pytest.raises(IndexingError, match="embedding_unavailable"):
                        await index.index_chunks([c])
                    assert stored == {}
                    return
                await index.index_chunks([c])
                await index.index_chunks([c])
                assert list(stored) == [str(c.chunk_id)]
                point = stored[str(c.chunk_id)]
                assert point["payload"] == {
                    **c.model_dump(mode="json"),
                    "searchable": True,
                }
                assert point["vector"]["dense"] == [1.0] * 1024
                assert point["vector"]["sparse"]["indices"] == [0]
                assert point["vector"]["sparse"]["values"] == pytest.approx(
                    [2.2 / 1.303515625]
                )
            finally:
                await client.close()

    asyncio.run(run())
