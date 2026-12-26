"""Requirements: SH-13, IDX-01, AUTH-04 and D-116 (real server only)."""

import asyncio
import hashlib
import os
from uuid import uuid4

import pytest
from qdrant_client import AsyncQdrantClient
from qdrant_client import models as m

from ragger.contracts.chunks import Chunk
from ragger.qdrant import ChunkVectors, Principal, QdrantIndex, Scope, acl_filter


def chunk(owner="alice", groups=()):
    return Chunk(
        chunk_id=uuid4(),
        doc_id=uuid4(),
        title="Test",
        page=1,
        page_end=None,
        section=None,
        path="Test",
        kind="text",
        text="text",
        content_hash=hashlib.sha256(b"text").hexdigest(),
        owner_id=owner,
        group_ids=groups,
    )


def vectors():
    return ChunkVectors(
        dense=[1.0] + [0.0] * 1023,
        sparse=m.SparseVector(indices=[1, 2], values=[1.0, 2.0]),
    )


def test_missing_principal_is_denied():
    with pytest.raises(PermissionError):
        acl_filter(None)


def test_admin_principal_has_no_ownership_restriction_only_visibility():
    principal = Principal(
        kind="admin",
        id="admin",
        owner_id=None,
        group_ids=(),
    )

    user = Principal(owner_id="alice", group_ids=())
    admin_filter, user_filter = acl_filter(principal), acl_filter(user)

    assert admin_filter.must_not == user_filter.must_not
    assert admin_filter.must == user_filter.must[1:]  # bez "owner OR groups"


@pytest.mark.parametrize(
    "dense,sparse",
    [
        ([1.0], m.SparseVector(indices=[1], values=[1.0])),
        ([float("nan")] * 1024, m.SparseVector(indices=[], values=[])),
        ([1.0] * 1024, m.SparseVector(indices=[1, 1], values=[1.0, 2.0])),
        ([1.0] * 1024, m.SparseVector(indices=[-1], values=[1.0])),
    ],
)
def test_invalid_vectors_rejected(dense, sparse):
    with pytest.raises(ValueError):
        ChunkVectors(dense=dense, sparse=sparse)


@pytest.fixture
def server_url():
    url = os.environ.get("QDRANT_TEST_URL")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("CI requires QDRANT_TEST_URL for real Qdrant integration")
        pytest.skip("Set QDRANT_TEST_URL to an isolated Qdrant v1.16.3")
    return url


@pytest.mark.integration
@pytest.mark.parametrize("using", ["dense", "sparse"])
def test_acl_real_qdrant(server_url, using):
    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        name = "test_" + uuid4().hex
        index = QdrantIndex(client, collection_name=name)
        try:
            await index.provision()
            own, shared, foreign = (
                chunk(),
                chunk("bob", ("team-a",)),
                chunk("bob", ("team-b",)),
            )
            items = [own, shared, foreign]

            async def supplied(chunks):
                return {c.chunk_id: vectors() for c in chunks}

            index.vector_provider = supplied
            await index.index_chunks(items)
            principal = Principal(owner_id="alice", group_ids=("team-a",))
            query = vectors().dense if using == "dense" else vectors().sparse

            async def ids(scope=None, who=principal):
                hits = await index.query(
                    principal=who, vector=query, using=using, scope=scope
                )
                return {h.id for h in hits}

            assert await ids() == {str(own.chunk_id), str(shared.chunk_id)}
            assert await ids(Scope(owner_id="bob", group_ids=("team-b",))) == set()
            assert await ids(Scope(doc_ids=(foreign.doc_id,))) == set()
            assert await ids(Scope(group_ids=("team-b",))) == set()
            assert await ids(Scope(owner_id="bob")) == {str(shared.chunk_id)}
            assert await ids(Scope(doc_ids=())) == set()
            assert await ids(who=Principal(owner_id="eve", group_ids=())) == set()
            with pytest.raises(PermissionError):
                await ids(who=None)
            # Raw malformed points must not become public via either ACL branch.
            for payload in ({"owner_id": "alice"}, {"group_ids": ["team-a"]}, {}):
                await client.upsert(
                    name,
                    [
                        m.PointStruct(
                            id=str(uuid4()),
                            vector={
                                "dense": vectors().dense,
                                "sparse": vectors().sparse,
                            },
                            payload=payload,
                        )
                    ],
                    wait=True,
                )
            assert await ids() == {str(own.chunk_id), str(shared.chunk_id)}
        finally:
            await client.delete_collection(name)
            await client.close()

    asyncio.run(scenario())


@pytest.mark.integration
@pytest.mark.parametrize("using", ["dense", "sparse"])
def test_d116_foreign_owner_and_group_see_no_points(server_url, using):
    """D-116: na żywym Qdrant cudzy owner_id / group_id nie widzi cudzych punktów."""

    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        name = "test_" + uuid4().hex
        index = QdrantIndex(client, collection_name=name)
        try:
            await index.provision()
            own = chunk("alice", ("team-a",))
            foreign = chunk("carol", ("team-b",))

            async def supplied(chunks):
                return {c.chunk_id: vectors() for c in chunks}

            index.vector_provider = supplied
            await index.index_chunks([own, foreign])
            query = vectors().dense if using == "dense" else vectors().sparse

            async def visible(who: Principal) -> set[str]:
                hits = await index.query(principal=who, vector=query, using=using)
                return {h.id for h in hits}

            eve_hits = await visible(Principal(owner_id="eve", group_ids=()))
            assert eve_hits == set()
            mallory_team_a = await visible(
                Principal(owner_id="mallory", group_ids=("team-a",))
            )
            assert str(foreign.chunk_id) not in mallory_team_a
            assert str(own.chunk_id) in mallory_team_a
            mallory_team_b = await visible(
                Principal(owner_id="mallory", group_ids=("team-b",))
            )
            assert str(own.chunk_id) not in mallory_team_b
            assert str(foreign.chunk_id) in mallory_team_b
        finally:
            await client.delete_collection(name)
            await client.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_provision_and_upsert_visibility(server_url):
    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        name = "test_" + uuid4().hex
        index = QdrantIndex(client, collection_name=name)
        c = chunk()

        async def supplied(chunks):
            return {item.chunk_id: vectors() for item in chunks}

        index.vector_provider = supplied
        try:
            await index.provision()
            await index.provision()
            info = await client.get_collection(name)
            assert set(info.config.params.vectors) == {"dense"}
            assert info.config.params.vectors["dense"].size == 1024
            assert info.config.params.vectors["dense"].distance == m.Distance.COSINE
            assert (
                info.config.params.sparse_vectors["sparse"].modifier == m.Modifier.IDF
            )
            assert {k: v.data_type.value for k, v in info.payload_schema.items()} == {
                "doc_id": "keyword",
                "owner_id": "keyword",
                "group_ids": "keyword",
                "content_hash": "keyword",
                "page": "integer",
                "searchable": "bool",
                "layer_hidden": "bool",
                "analysis_id": "keyword",
            }
            await index.index_chunks([])
            await index.index_chunks([c])
            await index.index_chunks([c])
            assert (await client.count(name, exact=True)).count == 1
            (point,) = await client.retrieve(name, [str(c.chunk_id)], with_vectors=True)
            assert point.payload == {**c.model_dump(mode="json"), "searchable": True}
            assert set(point.vector) == {"dense", "sparse"}
            updated = c.model_copy(
                update={
                    "text": "updated",
                    "content_hash": hashlib.sha256(b"updated").hexdigest(),
                }
            )
            await index.index_chunks([updated])
            (updated_point,) = await client.retrieve(name, [str(c.chunk_id)])
            assert updated_point.payload["text"] == "updated"
            assert (await client.count(name, exact=True)).count == 1
            with pytest.raises(ValueError):
                await index.index_chunks([c, c])
            await client.delete_payload_index(name, "page", wait=True)
            await index.provision()
            assert "page" in (await client.get_collection(name)).payload_schema
            await client.delete_payload_index(name, "page", wait=True)
            await client.create_payload_index(
                name, "page", m.PayloadSchemaType.KEYWORD, wait=True
            )
            with pytest.raises(ValueError, match="schema"):
                await index.provision()
            assert (await client.count(name, exact=True)).count == 1
        finally:
            await client.delete_collection(name)
            await client.close()

    asyncio.run(scenario())


def test_index_errors_and_missing_visibility_are_not_success():
    from unittest.mock import AsyncMock

    from ragger.contracts.index import IndexingError

    async def scenario():
        client = AsyncMock(spec=AsyncQdrantClient)
        index = QdrantIndex(client)
        c = chunk()
        with pytest.raises(IndexingError, match="index_unavailable"):
            await index.index_chunks([c])
        index.ready = True
        with pytest.raises(IndexingError, match="embedding_unavailable"):
            await index.index_chunks([c])

        async def broken(chunks):
            raise RuntimeError("synthetic-private-provider-detail")

        index.vector_provider = broken
        with pytest.raises(IndexingError, match="embedding_unavailable") as exc:
            await index.index_chunks([c])
        assert "synthetic-private" not in str(exc.value)

        async def supplied(chunks):
            return {c.chunk_id: vectors()}

        index.vector_provider = supplied
        client.upsert.return_value = m.UpdateResult(status=m.UpdateStatus.COMPLETED)
        client.retrieve.return_value = []
        with pytest.raises(IndexingError, match="index_unavailable"):
            await index.index_chunks([c])
        client.upsert.side_effect = RuntimeError("synthetic-private-server-detail")
        with pytest.raises(IndexingError, match="index_unavailable") as exc:
            await index.index_chunks([c])
        assert "synthetic-private" not in str(exc.value)

    asyncio.run(scenario())


@pytest.mark.integration
@pytest.mark.parametrize("bad", ["missing", "extra", "mutated"])
def test_invalid_batch_leaves_existing_points_unchanged(server_url, bad):
    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        name = "test_" + uuid4().hex
        index = QdrantIndex(client, collection_name=name)
        c = chunk()

        async def supplied(chunks):
            result = {c.chunk_id: vectors()}
            if bad == "missing":
                result.clear()
            elif bad == "extra":
                result[uuid4()] = vectors()
            else:
                result[c.chunk_id].dense[0] = float("nan")
            return result

        try:
            await index.provision()
            index.vector_provider = supplied
            with pytest.raises(ValueError):
                await index.index_chunks([c])
            assert (await client.count(name, exact=True)).count == 0
        finally:
            await client.delete_collection(name)
            await client.close()

    asyncio.run(scenario())


@pytest.mark.integration
@pytest.mark.parametrize(
    "mismatch", ["dimension", "distance", "sparse", "extra", "multivector"]
)
def test_incompatible_collection_is_never_recreated(server_url, mismatch):
    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        name = "test_" + uuid4().hex
        dense = {
            "dense": m.VectorParams(
                size=3 if mismatch == "dimension" else 1024,
                distance=m.Distance.DOT
                if mismatch == "distance"
                else m.Distance.COSINE,
            )
        }
        if mismatch == "multivector":
            dense["dense"].multivector_config = m.MultiVectorConfig(
                comparator=m.MultiVectorComparator.MAX_SIM
            )
        if mismatch == "extra":
            dense["other"] = m.VectorParams(size=1, distance=m.Distance.COSINE)
        try:
            await client.create_collection(
                name,
                vectors_config=dense,
                sparse_vectors_config={
                    "sparse": m.SparseVectorParams(
                        modifier=None if mismatch == "sparse" else m.Modifier.IDF
                    )
                },
            )
            index = QdrantIndex(client, collection_name=name)
            with pytest.raises(ValueError, match="schema"):
                await index.provision()
            assert not index.ready
            assert (await client.get_collection(name)).config.params.vectors == dense
        finally:
            await client.delete_collection(name)
            await client.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_other_owner_cannot_replace_existing_chunk(server_url):
    from ragger.contracts.index import IndexingError

    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        name = "test_" + uuid4().hex
        index = QdrantIndex(client, collection_name=name)
        original = chunk()

        async def supplied(items):
            return {c.chunk_id: vectors() for c in items}

        index.vector_provider = supplied
        try:
            await index.provision()
            await index.index_chunks([original])
            with pytest.raises(IndexingError, match="index_unavailable"):
                await index.index_chunks(
                    [original.model_copy(update={"owner_id": "mallory"})]
                )
            hits = await index.query(
                principal=Principal(owner_id="alice", group_ids=()),
                vector=vectors().dense,
                using="dense",
            )
            expected_payload = {**original.model_dump(mode="json"), "searchable": True}
            assert [p.payload for p in hits] == [expected_payload]
            assert (
                await index.query(
                    principal=Principal(owner_id="mallory", group_ids=()),
                    vector=vectors().dense,
                    using="dense",
                )
                == []
            )
        finally:
            await client.delete_collection(name)
            await client.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_dictionary_epoch_must_match_collection(server_url, tmp_path):
    from ragger.bm25 import PolishBM25
    from ragger.contracts.index import IndexingError

    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        name = "test_" + uuid4().hex
        first = PolishBM25(tmp_path / "first.sqlite3")
        index = QdrantIndex(
            client, collection_name=name, dictionary_id=first.dictionary_id
        )
        try:
            await index.provision()
            restarted = QdrantIndex(
                client,
                collection_name=name,
                dictionary_id=PolishBM25(first.path).dictionary_id,
            )
            await restarted.provision()
            assert restarted.ready
            replacement = PolishBM25(tmp_path / "replacement.sqlite3")
            wrong = QdrantIndex(
                client, collection_name=name, dictionary_id=replacement.dictionary_id
            )
            with pytest.raises(IndexingError, match="index_unavailable"):
                await wrong.provision()
            assert not wrong.ready
            await index.provision()
            assert (
                await index.query(
                    principal=Principal(owner_id="alice", group_ids=()),
                    vector=vectors().dense,
                    using="dense",
                )
                == []
            )
        finally:
            await client.delete_collection(name)
            await client.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_list_chunks_for_document_returns_searchable_payload(server_url):
    """Live Qdrant: chunk preview reads indexed points, not an in-memory dict."""

    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        name = "test_" + uuid4().hex
        index = QdrantIndex(client, collection_name=name)
        own = chunk()
        other = chunk()

        async def supplied(items):
            return {c.chunk_id: vectors() for c in items}

        index.vector_provider = supplied
        try:
            await index.provision()
            await index.index_chunks([own, other])
            listed = await index.list_chunks_for_document(own.doc_id)
            assert [item.chunk_id for item in listed] == [own.chunk_id]
            assert listed[0].text == "text"
            assert await index.list_chunks_for_document(uuid4()) == []
            await index.set_document_searchable(own.doc_id, searchable=False)
            assert await index.list_chunks_for_document(own.doc_id) == []
        finally:
            await client.delete_collection(name)
            await client.close()

    asyncio.run(scenario())


@pytest.mark.integration
def test_app_state_lists_chunks_from_qdrant_indexer(server_url, tmp_path, monkeypatch):
    """GET /chunks uses AppState; Qdrant indexer must not look like an empty catalog."""
    from ragger.app_state import build_state
    from ragger.config import Settings

    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))

    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        name = "test_" + uuid4().hex
        index = QdrantIndex(client, collection_name=name)
        stored = chunk()

        async def supplied(items):
            return {c.chunk_id: vectors() for c in items}

        index.vector_provider = supplied
        try:
            await index.provision()
            await index.index_chunks([stored])
            state = build_state(Settings(), indexer=index)
            listed = await state.chunks_for_document(stored.doc_id)
            assert [item.chunk_id for item in listed] == [stored.chunk_id]
            assert listed[0].text == "text"
        finally:
            await client.delete_collection(name)
            await client.close()

    asyncio.run(scenario())
