"""Faza C: SimplyBot seed and corpus grants (group_ids in Qdrant)."""

from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest
from qdrant_client import AsyncQdrantClient
from qdrant_client import models as m
from test_qdrant import chunk, vectors

from ragger.auth.keys import ApiKeyService
from ragger.cli import main as cli_main
from ragger.qdrant import Principal, QdrantIndex, Scope

PEPPER = "p" * 40


def _env(monkeypatch, tmp_path):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("RAGGER_API_KEY_PEPPER", PEPPER)


def test_seed_simplybot_is_idempotent_and_mints_one_key(tmp_path, monkeypatch, capsys):
    _env(monkeypatch, tmp_path)
    assert cli_main(["seed", "simplybot"]) == 0
    first = capsys.readouterr().out
    token = next(
        line.split(": ", 1)[1]
        for line in first.splitlines()
        if line.startswith("key: ")
    )
    assert cli_main(["seed", "simplybot"]) == 0
    second = capsys.readouterr().out
    assert "key:" not in second and token not in second
    service = ApiKeyService(tmp_path / "sqlite" / "ragger.db", PEPPER)
    try:
        assert service.list_applications() == [("simplybot", ("simplybot",))]
        assert len([k for k in service.list_keys() if not k.revoked_at]) == 1
        assert service.authenticate(token, "read").group_ids == {"simplybot"}
    finally:
        service.close()


def test_seed_after_revoke_does_not_resurrect_silently(tmp_path, monkeypatch, capsys):
    _env(monkeypatch, tmp_path)
    cli_main(["seed", "simplybot"])
    capsys.readouterr()
    cli_main(["key", "list"])
    key_id = capsys.readouterr().out.split("\t")[0]
    assert cli_main(["key", "revoke", key_id]) == 0
    assert cli_main(["seed", "simplybot"]) == 0
    assert "key: " in capsys.readouterr().out  # revoked -> a fresh key is issued once


def test_grant_unknown_group_is_rejected(tmp_path, monkeypatch, capsys):
    _env(monkeypatch, tmp_path)
    assert cli_main(["corpus", "grant", "--group", "nope"]) == 2
    assert "unknown group" in capsys.readouterr().err


@pytest.mark.integration
def test_grant_makes_document_visible_only_to_that_group(server_url):
    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        index = QdrantIndex(client, collection_name="test_grant_" + uuid4().hex)
        mine, other = chunk("local", ()), chunk("local", ("foreign",))
        try:
            await index.provision()
            await client.upsert(
                index.collection_name,
                [
                    m.PointStruct(
                        id=str(c.chunk_id),
                        payload=c.model_dump(mode="json"),
                        vector={"dense": vectors().dense, "sparse": vectors().sparse},
                    )
                    for c in (mine, other)
                ],
                wait=True,
            )
            bot = Principal(owner_id=None, group_ids=("simplybot",), kind="api_key")

            async def hits():
                pts = await index.query(
                    principal=bot, vector=vectors().dense, using="dense"
                )
                return {str(p.id) for p in pts}

            assert await hits() == set()
            await index.set_document_groups(mine.doc_id, ["simplybot"])
            assert await hits() == {str(mine.chunk_id)}
            # Scope cannot widen: another group's document stays invisible.
            scoped = await index.query(
                principal=bot,
                vector=vectors().dense,
                using="dense",
                scope=Scope(doc_ids=(other.doc_id,)),
            )
            assert scoped == []
        finally:
            await client.delete_collection(index.collection_name)
            await client.close()

    asyncio.run(scenario())


def test_structural_chunks_carry_document_groups():
    from uuid import UUID

    from ragger.ingest.chunking import structural_chunks
    from ragger.ingest.docling import IngestPdfResult

    md = "# T\n\nAkapit o opłatach."
    ingested = IngestPdfResult(markdown=md, pages={1: md}, tables=())
    doc = UUID("6f3b2c5a-7d3e-4a1b-9c8d-2e1f0a9b8c7d")
    chunks = structural_chunks(doc, ingested, title="T", group_ids=("simplybot",))
    assert chunks and all(c.group_ids == ("simplybot",) for c in chunks)
    assert all(c.group_ids == () for c in structural_chunks(doc, ingested, title="T"))
