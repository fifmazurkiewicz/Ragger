"""RG-title-backfill: slug titles of existing documents (SQLite + Qdrant payload)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from qdrant_client import AsyncQdrantClient
from qdrant_client import models as m
from test_qdrant import chunk, vectors

from ragger.cli import main as cli_main
from ragger.db.store import IngestStore
from ragger.qdrant import QdrantIndex

SLUG = "karta-kredytowa--regulamin-wydawania-karty"
PDF_WITH_TITLE = b"%PDF-1.4\n/Title (Tytul z metadanych)"


def _env(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("RAGGER_API_KEY_PEPPER", "p" * 40)
    (tmp_path / "sqlite").mkdir(exist_ok=True)


def _add(store: IngestStore, data: Path, filename: str, title: str, body: bytes):
    doc_id = uuid4()
    key = f"pdfs/{doc_id}.pdf"
    (data / "pdfs").mkdir(parents=True, exist_ok=True)
    (data / key).write_bytes(body)
    store.queue_document(
        doc_id=doc_id,
        job_id=uuid4(),
        batch_id=uuid4(),
        filename=filename,
        title=title,
        content_hash="0" * 64,
        storage_key=key,
        created_at=datetime.now(UTC),
        group_ids=[],
        metadata={},
    )
    return doc_id


def _titles(tmp_path: Path) -> dict[UUID, str]:
    store = IngestStore(tmp_path / "sqlite" / "ragger.db")
    return {d: store.document_title(d) or "" for d in store.document_ids()}


def test_dry_run_lists_changes_and_writes_nothing(tmp_path, monkeypatch, capsys):
    _env(monkeypatch, tmp_path)
    store = IngestStore(tmp_path / "sqlite" / "ragger.db")
    store.init_schema()
    doc = _add(store, tmp_path, f"{SLUG}.pdf", SLUG, b"%PDF-1.4")
    assert cli_main(["corpus", "backfill-titles", "--dry-run"]) == 0
    out = capsys.readouterr()
    assert f"{SLUG}\t->\tKarta kredytowa — regulamin wydawania karty" in out.out
    assert _titles(tmp_path)[doc] == SLUG


def test_dry_run_prefers_file_metadata_and_keeps_curated_titles(
    tmp_path, monkeypatch, capsys
):
    _env(monkeypatch, tmp_path)
    store = IngestStore(tmp_path / "sqlite" / "ragger.db")
    store.init_schema()
    _add(store, tmp_path, "a-b.pdf", "a-b", PDF_WITH_TITLE)
    _add(store, tmp_path, "c-d.pdf", "Ręcznie nadany tytuł", b"%PDF-1.4")
    _add(store, tmp_path, "e-f.pdf", "e-f", b"%PDF-1.4")
    assert cli_main(["corpus", "backfill-titles", "--dry-run"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert sorted(line.split("\t")[3] for line in lines) == [
        "E f",
        "Tytul z metadanych",
    ]


def test_missing_stored_file_falls_back_to_filename(tmp_path, monkeypatch, capsys):
    _env(monkeypatch, tmp_path)
    store = IngestStore(tmp_path / "sqlite" / "ragger.db")
    store.init_schema()
    doc = _add(store, tmp_path, "a-b.pdf", "a-b", b"%PDF-1.4")
    (tmp_path / "pdfs" / f"{doc}.pdf").unlink()
    assert cli_main(["corpus", "backfill-titles", "--dry-run"]) == 0
    assert capsys.readouterr().out.split("\t")[3].strip() == "A b"


@pytest.mark.integration
def test_backfill_rewrites_sqlite_and_payload_and_is_idempotent(
    server_url, tmp_path, monkeypatch, capsys
):
    _env(monkeypatch, tmp_path)
    collection = "test_titles_" + uuid4().hex
    monkeypatch.setenv("QDRANT_URL", server_url)
    monkeypatch.setenv("QDRANT_COLLECTION_ALIAS", collection)
    store = IngestStore(tmp_path / "sqlite" / "ragger.db")
    store.init_schema()
    doc = _add(store, tmp_path, f"{SLUG}.pdf", SLUG, b"%PDF-1.4")
    plain = chunk().model_copy(update={"doc_id": doc, "title": SLUG, "path": SLUG})
    sectioned = chunk().model_copy(
        update={"doc_id": doc, "title": SLUG, "section": "§ 1", "path": f"{SLUG} › § 1"}
    )

    async def seed():
        client = AsyncQdrantClient(url=server_url)
        index = QdrantIndex(client, collection_name=collection)
        await index.provision()
        await client.upsert(
            collection,
            [
                m.PointStruct(
                    id=str(c.chunk_id),
                    payload={**c.model_dump(mode="json"), "searchable": True},
                    vector={"dense": vectors().dense, "sparse": vectors().sparse},
                )
                for c in (plain, sectioned)
            ],
            wait=True,
        )
        return client, index

    async def read(index):
        return {c.chunk_id: c for c in await index.list_chunks_for_document(doc)}

    client, index = asyncio.run(seed())
    try:
        assert cli_main(["corpus", "backfill-titles"]) == 0
        new = "Karta kredytowa — regulamin wydawania karty"
        assert _titles(tmp_path)[doc] == new
        got = asyncio.run(read(index))
        assert got[plain.chunk_id].path == new
        assert got[sectioned.chunk_id].path == f"{new} › § 1"
        assert {c.title for c in got.values()} == {new}
        capsys.readouterr()
        assert cli_main(["corpus", "backfill-titles", "--dry-run"]) == 0
        assert capsys.readouterr().out == ""
    finally:
        asyncio.run(client.delete_collection(collection))
        asyncio.run(client.close())
