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
def test_retrieval_top_k_acl_and_embedding_fallback(server_url, tmp_path, degraded):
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
                assert pipeline.retrieval_top_k == 30
                assert len(lists.bm25) == 30
                assert {str(p.id) for p in lists.bm25} <= allowed
                assert len(lists.knn) == (0 if degraded else 30)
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


def point(identifier, score=0.9):
    from qdrant_client.models import ScoredPoint

    return ScoredPoint(id=identifier, version=0, score=score, payload={"text": "test"})


def test_rrf_literal_oracle_positions_and_deterministic_ties():
    from ragger.search import Retrieval, fuse

    # A at ranks 1 and 2; B at BM25 rank2; C at kNN rank1.
    rows = fuse(
        Retrieval(
            [point("a", 99), point("b", 3)], [point("c", 0.9), point("a", 0.8)], []
        )
    )
    assert [r.chunk_id for r in rows] == ["a", "c", "b"]
    assert [r.score for r in rows] == pytest.approx(
        [0.03252247488101534, 0.01639344262295082, 0.016129032258064516]
    )
    assert rows[0].bm25 == (1, 99)
    assert rows[0].knn == (2, 0.8)
    assert rows[1].bm25 == (None, None)
    assert rows[2].knn == (None, None)
    tied = fuse(Retrieval([point("b")], [point("a")], []))
    assert [r.chunk_id for r in tied] == ["a", "b"]
    assert fuse(Retrieval([], [], [])) == []


def test_rrf_keeps_only_best30():
    from ragger.search import Retrieval, fuse

    rows = fuse(Retrieval([point(str(i)) for i in range(50)], [], []))
    assert len(rows) == 30
    assert [r.chunk_id for r in rows] == [str(i) for i in range(30)]
    assert rows[-1].score == pytest.approx(1 / 90)


def test_debug_trace_has_all_candidates_positions_without_content():
    from ragger.search import Retrieval, fuse, stage_trace

    retrieval = Retrieval([point("a", 3), point("b", 2)], [point("a", 0.9)], [])
    trace = stage_trace(retrieval, fuse(retrieval))
    assert [(p.chunk_id, p.rank, p.score, p.p_yes) for p in trace.bm25] == [
        ("a", 1, 3, None),
        ("b", 2, 2, None),
    ]
    assert [(p.chunk_id, p.rank) for p in trace.knn] == [("a", 1)]
    assert trace.rrf[0].bm25.rank == trace.rrf[0].knn.rank == 1
    assert trace.rrf[1].knn.rank is None
    assert "text" not in trace.model_dump_json()
    empty = stage_trace(Retrieval([], [], []), [])
    assert empty.model_dump() == {
        "bm25": [],
        "knn": [],
        "rrf": [],
        "drex": None,
        "drex_skipped": None,
        "gemini_decisions": None,
        "gemini_decisions_skipped": None,
        "rerank": None,
        "rerank_skipped": False,
        "query_rewrite": None,
        "agent_loop": None,
        "agent_loop_chosen_step": None,
        "decision_skip_reason": None,
    }
