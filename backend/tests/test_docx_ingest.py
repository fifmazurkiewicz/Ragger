"""RG-docx-ingest: DOCX accepted next to PDF; unsafe files rejected; no page numbers."""

from __future__ import annotations

import asyncio
import io
import time
import zipfile
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openrouter_mock import openrouter_transport
from qdrant_client import AsyncQdrantClient
from test_bm25 import tokenizer
from test_qdrant import chunk

from ragger.bm25 import PolishBM25
from ragger.decisions import OpenRouterDecisions
from ragger.embeddings import OpenRouterEmbeddings
from ragger.indexing import TextChunkIndexer
from ragger.ingest import structural_chunks
from ragger.ingest.docling import IngestPdfResult, IngestTable
from ragger.qdrant import Principal
from ragger.search import SearchPipeline
from ragger.search_api import get_principal, router
from ragger.storage import MIME_DOCX, validate_upload

CONTENT_TYPES = (
    '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/'
    'package/2006/content-types"><Override PartName="/word/document.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.'
    'document.main+xml"/></Types>'
)
MACRO_TYPES = CONTENT_TYPES.replace(
    "document.main+xml", "document.macroEnabled.main+xml"
)


def make_docx(
    extra: dict[str, bytes] | None = None,
    content_types: str = CONTENT_TYPES,
    body: str = "Opłata za przelew wynosi 5 zł.",
) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/'
            f'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>{body}</w:t>'
            "</w:r></w:p></w:body></w:document>",
        )
        for name, data in (extra or {}).items():
            archive.writestr(name, data)
    return buffer.getvalue()


def check(body: bytes, name: str = "regulamin.docx", mime: str | None = MIME_DOCX):
    return validate_upload(filename=name, content_type=mime, body=body)


def test_valid_docx_is_accepted():
    assert check(make_docx()) is None
    assert check(make_docx(), mime=None) is None


@pytest.mark.parametrize(
    "body",
    [
        make_docx({"word/vbaProject.bin": b"macro"}),
        make_docx(content_types=MACRO_TYPES),
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 64,  # encrypted OOXML (OLE)
        b"%PDF-1.4\n",
        b"PK\x03\x04 not really a zip",
        make_docx().replace(b"word/document.xml", b"word/documenX.xml"),
    ],
    ids=[
        "macro-part",
        "macro-content-type",
        "encrypted-ole",
        "pdf",
        "broken",
        "no-doc",
    ],
)
def test_unsafe_or_foreign_docx_is_rejected(body):
    assert check(body) == "invalid_docx"


def test_docm_extension_and_wrong_mime_are_rejected():
    assert validate_upload(
        filename="makro.docm", content_type=MIME_DOCX, body=make_docx()
    ) == ("invalid_pdf")  # not a .docx name: handled as PDF → rejected
    assert check(make_docx(), mime="application/pdf") == "invalid_docx"


def test_zip_bomb_is_rejected_by_inflated_size(monkeypatch):
    monkeypatch.setattr("ragger.storage.DOCX_MAX_UNCOMPRESSED_BYTES", 1024 * 1024)
    bomb = make_docx({"word/media/bomb.bin": b"\0" * (3 * 1024 * 1024)})
    assert len(bomb) < 100_000  # tiny on the wire, large when inflated
    assert check(bomb) == "invalid_docx"


def test_too_many_entries_is_rejected(monkeypatch):
    monkeypatch.setattr("ragger.storage.DOCX_MAX_ENTRIES", 5)
    many = make_docx({f"word/p{i}.xml": b"x" for i in range(10)})
    assert check(many) == "invalid_docx"


def test_chunks_without_pages_have_null_page_and_section_locator():
    ingested = IngestPdfResult(
        markdown="# Regulamin\n\n## Opłaty\n\n"
        "Przelew krajowy kosztuje 5 zł miesięcznie.\n\n"
        "| A | B |\n|---|---|\n| 1 | 2 |\n",
        pages={},
        tables=(
            IngestTable(
                index=0,
                page=None,
                page_end=None,
                markdown="| A | B |\n|---|---|\n| 1 | 2 |",
            ),
        ),
    )
    chunks = structural_chunks(uuid4(), ingested, title="Regulamin")
    assert chunks and all(c.page is None and c.page_end is None for c in chunks)
    assert {c.section for c in chunks} == {"Regulamin › Opłaty"}
    assert {c.kind for c in chunks} == {"text", "table"}


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("RAGGER_API_KEY_PEPPER", raising=False)

    def stub_docx(path: Path, /, *, ocr: bool = False) -> IngestPdfResult:
        assert path.suffix == ".docx" and zipfile.is_zipfile(path)
        return IngestPdfResult(
            markdown="# Regulamin\n\n## Opłaty\n\nPrzelew kosztuje 5 zł.",
            pages={},
            tables=(),
        )

    from ragger.index.memory import MemoryChunkIndexer
    from ragger.main import create_app

    app = create_app()
    with TestClient(app) as test_client:
        from conftest import open_ingest_without_bearer

        open_ingest_without_bearer(test_client)
        state = test_client.app.state.ragger
        memory_index = MemoryChunkIndexer()
        state.indexer = memory_index
        state.worker._indexer = memory_index  # type: ignore[attr-defined]
        state.worker._docx_ingest = stub_docx  # type: ignore[method-assign]
        yield test_client, state


def wait_job(client: TestClient, job_id: str) -> dict:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        body = client.get(f"/v1/jobs/{UUID(job_id)}").json()
        if body["status"] in ("completed", "failed"):
            return body
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_upload_docx_is_indexed_without_pages(client):
    test_client, state = client
    response = test_client.post(
        "/v1/documents",
        files=[("files[]", ("regulamin.docx", make_docx(), MIME_DOCX))],
    )
    assert response.status_code == 202
    item = response.json()["items"][0]
    assert item["status"] == "queued"
    job = wait_job(test_client, item["job_id"])
    assert job["status"] == "completed" and job["chunks_count"] >= 1
    assert (state.settings.pdfs_dir() / f"{item['doc_id']}.docx").is_file()
    chunks = test_client.get(f"/v1/documents/{item['doc_id']}/chunks").json()
    assert all(c["page"] is None for c in chunks["items"])
    assert {c["section"] for c in chunks["items"]} == {"Regulamin › Opłaty"}


@pytest.mark.parametrize(
    "name,body",
    [
        ("makro.docx", make_docx({"word/vbaProject.bin": b"x"})),
        ("podszyty.docx", b"%PDF-1.4\n"),
        ("regulamin.docx", b"\xd0\xcf\x11\xe0" + b"\0" * 32),
    ],
)
def test_upload_rejects_unsafe_docx(client, name, body):
    test_client, state = client
    response = test_client.post(
        "/v1/documents", files=[("files[]", (name, body, MIME_DOCX))]
    )
    item = response.json()["items"][0]
    assert item["status"] == "rejected"
    assert item["error"]["error"] == "invalid_docx"
    assert not list(state.settings.pdfs_dir().glob("*.docx"))


def test_replace_cannot_change_document_type(client):
    test_client, _ = client
    queued = test_client.post(
        "/v1/documents",
        files=[("files[]", ("a.pdf", b"%PDF-1.4\n% x\n", "application/pdf"))],
    ).json()["items"][0]
    wait_job(test_client, queued["job_id"])
    response = test_client.put(
        f"/v1/documents/{queued['doc_id']}",
        files={"file": ("a.docx", make_docx(), MIME_DOCX)},
    )
    assert response.status_code == 422


@pytest.mark.integration
def test_search_returns_docx_chunk_with_null_page(server_url, tmp_path):
    async def scenario():
        client = AsyncQdrantClient(url=server_url)
        bm25 = PolishBM25(tmp_path / "terms", nlp=tokenizer())
        item = chunk().model_copy(
            update={
                "title": "Regulamin",
                "page": None,
                "section": "Opłaty",
                "path": "Regulamin › Opłaty",
            }
        )
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_principal] = lambda: Principal(
            owner_id="alice", group_ids=()
        )
        async with httpx.AsyncClient(transport=openrouter_transport()) as provider:
            embeddings = OpenRouterEmbeddings(provider, "fake")
            index = TextChunkIndexer(client, embeddings, bm25)
            index.collection_name = "test_" + uuid4().hex
            app.state.search = SearchPipeline(
                index, bm25, embeddings, OpenRouterDecisions(provider, "fake")
            )
            try:
                await index.provision()
                await index.index_chunks([item])
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://test"
                ) as api:
                    response = await api.post(
                        "/v1/search", json={"query": "text", "top_k": 5}
                    )
                    assert response.status_code == 200
                    results = response.json()["results"]
                    assert [r["chunk_id"] for r in results] == [str(item.chunk_id)]
                    assert results[0]["page"] is None
                    assert results[0]["section"] == "Opłaty"
                    assert results[0]["source"]["label"] == "Regulamin"
            finally:
                await client.delete_collection(index.collection_name)
                await client.close()

    asyncio.run(scenario())


def test_real_docling_parses_docx_into_pageless_section_chunks(tmp_path):
    docx = pytest.importorskip("docx")
    pytest.importorskip("docling")
    from ragger.ingest import ingest_docx

    document = docx.Document()
    document.add_heading("Regulamin konta", 0)
    document.add_heading("Opłaty", 1)
    document.add_paragraph("Prowadzenie konta kosztuje 5 zł miesięcznie.")
    table = document.add_table(rows=2, cols=2)
    for cell, text in zip(
        table._cells, ["Usługa", "Cena", "Przelew", "0 zł"], strict=True
    ):
        cell.text = text
    path = tmp_path / "regulamin.docx"
    document.save(path)
    assert (
        validate_upload(
            filename=path.name, content_type=MIME_DOCX, body=path.read_bytes()
        )
        is None
    )

    ingested = ingest_docx(path)
    chunks = structural_chunks(uuid4(), ingested, title="Regulamin konta")
    assert ingested.pages == {}
    assert all(c.page is None for c in chunks)
    assert any(
        "5 zł" in c.text and c.section == "Regulamin konta › Opłaty" for c in chunks
    )
    assert any(c.kind == "table" and "Przelew" in c.text for c in chunks)
