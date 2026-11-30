"""API-07 / ING-10 on a real Qdrant: a trashed document must leave search results.

The in-memory indexer only toggles a flag; the actual guarantee is the Qdrant filter
(`searchable`), so this runs against a real server (QDRANT_TEST_URL, isolated)."""

import asyncio
from uuid import uuid4

import pytest
from qdrant_client import AsyncQdrantClient
from test_qdrant import chunk, server_url, vectors  # noqa: F401  (fixture)

from ragger.qdrant import Principal, QdrantIndex

OWNER = Principal(owner_id="alice", group_ids=())


def run_scenario(url, scenario):
    async def main():
        client = AsyncQdrantClient(url=url)
        index = QdrantIndex(client, collection_name="test_" + uuid4().hex)
        try:
            await index.provision()

            async def supplied(chunks):
                return {c.chunk_id: vectors() for c in chunks}

            index.vector_provider = supplied
            await scenario(index)
        finally:
            await client.delete_collection(index.collection_name)
            await client.close()

    asyncio.run(main())


async def visible_doc_ids(index, who=OWNER, using="dense"):
    query = vectors().dense if using == "dense" else vectors().sparse
    hits = await index.query(principal=who, vector=query, using=using)
    return {h.payload["doc_id"] for h in hits}


@pytest.mark.integration
@pytest.mark.parametrize("using", ["dense", "sparse"])
def test_trash_hides_and_restore_shows_only_that_document(server_url, using):  # noqa: F811
    async def scenario(index):
        kept, trashed = chunk("alice"), chunk("alice")
        await index.index_chunks([kept, trashed])
        both = {str(kept.doc_id), str(trashed.doc_id)}
        assert await visible_doc_ids(index, using=using) == both

        await index.set_document_searchable(trashed.doc_id, searchable=False)
        assert await visible_doc_ids(index, using=using) == {str(kept.doc_id)}

        await index.set_document_searchable(trashed.doc_id, searchable=True)
        assert await visible_doc_ids(index, using=using) == both

    run_scenario(server_url, scenario)


@pytest.mark.integration
def test_restore_never_widens_access(server_url):  # noqa: F811
    """A restored document is visible to its owner only, as before the trash."""

    async def scenario(index):
        mine = chunk("alice")
        await index.index_chunks([mine])
        await index.set_document_searchable(mine.doc_id, searchable=False)
        await index.set_document_searchable(mine.doc_id, searchable=True)
        stranger = Principal(owner_id="mallory", group_ids=())
        assert await visible_doc_ids(index, who=stranger) == set()
        assert await visible_doc_ids(index) == {str(mine.doc_id)}

    run_scenario(server_url, scenario)


@pytest.mark.integration
def test_purge_removes_the_chunks_for_good(server_url):  # noqa: F811
    async def scenario(index):
        gone, kept = chunk("alice"), chunk("alice")
        await index.index_chunks([gone, kept])
        await index.set_document_searchable(gone.doc_id, searchable=False)
        await index.delete_document_chunks(gone.doc_id)
        # Even "restoring" the flag finds nothing: the points no longer exist.
        await index.set_document_searchable(gone.doc_id, searchable=True)
        assert await visible_doc_ids(index) == {str(kept.doc_id)}

    run_scenario(server_url, scenario)


@pytest.mark.integration
def test_trashing_an_unknown_document_changes_nothing(server_url):  # noqa: F811
    async def scenario(index):
        kept = chunk("alice")
        await index.index_chunks([kept])
        await index.set_document_searchable(uuid4(), searchable=False)
        assert await visible_doc_ids(index) == {str(kept.doc_id)}

    run_scenario(server_url, scenario)
