"""RG-title-backfill: slug titles of existing documents (SQLite + Qdrant payload)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from qdrant_client import AsyncQdrantClient
from qdrant_client import models as m
from test_qdrant import vectors

from ragger.cli import main as cli_main
from ragger.db.store import IngestStore
from ragger.ingest.chunking import structural_chunks
from ragger.ingest.docling import IngestPdfResult
from ragger.qdrant import QdrantIndex
from ragger.title_backfill import clean_title, plan_title_backfill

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


class FakeIndex:
    def __init__(self, chunks_by_doc):
        self._chunks = chunks_by_doc

    async def list_chunks_for_document(self, doc_id):
        return list(self._chunks.get(doc_id, []))


def _chunks(doc_id: UUID, markdown: str, slug: str = SLUG):
    ingested = IngestPdfResult(markdown=markdown, pages={1: markdown}, tables=())
    return list(structural_chunks(doc_id, ingested, title=slug))


def _plan(tmp_path, chunks_by_doc=None):
    store = IngestStore(tmp_path / "sqlite" / "ragger.db")
    return asyncio.run(
        plan_title_backfill(store, tmp_path, FakeIndex(chunks_by_doc or {}))
    )


def _store(tmp_path) -> IngestStore:
    (tmp_path / "sqlite").mkdir(exist_ok=True)
    store = IngestStore(tmp_path / "sqlite" / "ragger.db")
    store.init_schema()
    return store


def test_title_comes_from_indexed_heading_with_polish_characters(tmp_path):
    store = _store(tmp_path)
    doc = _add(store, tmp_path, f"{SLUG}.pdf", SLUG, b"%PDF-1.4")
    md = "# regulamin wydawania i używania kart kredytowych\n\nTreść § 1.\n"
    [(got_doc, old, new)] = _plan(tmp_path, {doc: _chunks(doc, md)})
    assert (got_doc, old) == (doc, SLUG)
    assert new == "Regulamin wydawania i używania kart kredytowych"


def test_first_lines_of_first_chunk_skip_page_numbers_and_markup(tmp_path):
    store = _store(tmp_path)
    doc = _add(store, tmp_path, "a-b.pdf", "a-b", b"%PDF-1.4")
    md = "Strona 1 z 5\n\n**Tabela opłat i prowizji**\n\nKonto osobiste: 0 zł.\n"
    [(_, _, new)] = _plan(tmp_path, {doc: _chunks(doc, md, "a-b")})
    assert new == "Tabela opłat i prowizji"


def test_first_chunk_is_by_document_order_not_list_order(tmp_path):
    store = _store(tmp_path)
    doc = _add(store, tmp_path, "a-b.pdf", "a-b", b"%PDF-1.4")
    md = "# Pierwszy dział\n\nTekst A.\n\n# Drugi dział\n\nTekst B.\n"
    chunks = _chunks(doc, md, "a-b")
    [(_, _, new)] = _plan(tmp_path, {doc: list(reversed(chunks))})
    assert new == "Pierwszy dział"


def test_all_caps_heading_keeps_polish_letters_in_ordinary_case():
    assert clean_title("REGULAMIN RACHUNKU OSZCZĘDNOŚCIOWEGO") == (
        "Regulamin rachunku oszczędnościowego"
    )


def test_long_heading_is_trimmed_at_a_word_boundary():
    long = "Regulamin " + "bardzo długiej nazwy produktu " * 6
    got = clean_title(long)
    assert got is not None and len(got) <= 91 and got.endswith("…")
    assert not got[:-1].endswith(" ")


def test_without_indexed_content_falls_back_to_metadata_then_slug(tmp_path):
    store = _store(tmp_path)
    _add(store, tmp_path, "a-b.pdf", "a-b", PDF_WITH_TITLE)
    _add(store, tmp_path, "e-f.pdf", "e-f", b"%PDF-1.4")
    titles = sorted(new for _, _, new in _plan(tmp_path))
    assert titles == ["E f", "Tytul z metadanych"]


def test_curated_titles_are_kept_and_second_run_is_empty(tmp_path):
    store = _store(tmp_path)
    slug_doc = _add(store, tmp_path, "a-b.pdf", "a-b", b"%PDF-1.4")
    _add(store, tmp_path, "c-d.pdf", "Ręcznie nadany tytuł", b"%PDF-1.4")
    chunks = {slug_doc: _chunks(slug_doc, "# Regulamin karty\n\nTekst.\n", "a-b")}
    [(doc, _, new)] = _plan(tmp_path, chunks)
    assert doc == slug_doc
    store.update_document_title(doc, new)
    assert _plan(tmp_path, chunks) == []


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
    md = "# regulamin wydawania i używania karty\n\nTekst.\n\n## § 1\n\nTreść.\n"
    chunks = _chunks(doc, md)
    assert len(chunks) == 2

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
                for c in chunks
            ],
            wait=True,
        )
        return client, index

    async def read(index):
        return {c.chunk_id: c for c in await index.list_chunks_for_document(doc)}

    client, index = asyncio.run(seed())
    try:
        capsys.readouterr()
        assert cli_main(["corpus", "backfill-titles", "--dry-run"]) == 0
        assert "Regulamin wydawania i używania karty" in capsys.readouterr().out
        assert _titles(tmp_path)[doc] == SLUG
        assert cli_main(["corpus", "backfill-titles"]) == 0
        new = "Regulamin wydawania i używania karty"
        assert _titles(tmp_path)[doc] == new
        got = asyncio.run(read(index))
        assert {c.title for c in got.values()} == {new}
        for c in got.values():
            assert c.path == f"{new} › {c.section}"
        capsys.readouterr()
        assert cli_main(["corpus", "backfill-titles", "--dry-run"]) == 0
        assert capsys.readouterr().out == ""
    finally:
        asyncio.run(client.delete_collection(collection))
        asyncio.run(client.close())
