"""RG-manifest-titles: titles and source links come from the bank manifest, by sha256.

Expected behavior is the owner's decision (title = link text on the bank's page, from
dane/PKOBP/manifest.yaml), not the implementation.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openrouter_mock import openrouter_transport
from qdrant_client import AsyncQdrantClient
from test_bm25 import tokenizer
from test_qdrant import chunk

from ragger.bm25 import PolishBM25
from ragger.cli import main as cli_main
from ragger.db.store import IngestStore
from ragger.decisions import OpenRouterDecisions
from ragger.embeddings import OpenRouterEmbeddings
from ragger.indexing import TextChunkIndexer
from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app
from ragger.manifest import ManifestError, load_manifest
from ragger.qdrant import Principal
from ragger.search import SearchPipeline
from ragger.search_api import get_principal, router

PDF = b"%PDF-1.4\n% bank document\n"
SHA = hashlib.sha256(PDF).hexdigest()
TITLE = "Dział I. Rachunki oszczędnościowo-rozliczeniowe — PKO Konto za Zero"
URL = "https://www.pkobp.pl/api/public/abc.pdf"
PAGE = "https://www.pkobp.pl/oplaty-i-oprocentowanie/oplaty-i-prowizje"


def _manifest(path: Path, **overrides) -> Path:
    entry = {
        "file": "toip/01.pdf",
        "title": TITLE,
        "effective_from": "1 czerwca 2023",
        "url": URL,
        "source_page": PAGE,
        "sha256": SHA,
    }
    entry.update(overrides)
    path.write_text(
        yaml.safe_dump({"documents": [entry]}, allow_unicode=True), encoding="utf-8"
    )
    return path


def test_manifest_gives_title_link_and_validity_by_sha256(tmp_path):
    entry = load_manifest(_manifest(tmp_path / "m.yaml"))[SHA]
    assert entry.title == TITLE
    assert entry.metadata() == {
        "source_url": URL,
        "source_page": PAGE,
        "effective_from": "1 czerwca 2023",
    }


@pytest.mark.parametrize(
    "bad",
    [
        {"title": ""},
        {"title": "/a"},
        {"title": "a\\b"},
        {"title": "x" * 301},
        {"sha256": "nope"},
    ],
)
def test_manifest_entries_with_unusable_title_or_hash_are_skipped(tmp_path, bad):
    assert load_manifest(_manifest(tmp_path / "m.yaml", **bad)) == {}


def test_manifest_links_must_be_http_otherwise_dropped(tmp_path):
    entry = load_manifest(
        _manifest(tmp_path / "m.yaml", url="javascript:alert(1)", source_page="ftp://x")
    )[SHA]
    assert entry.source_url is None and entry.source_page is None
    assert entry.title == TITLE


def test_unreadable_manifest_is_an_error_not_a_crash(tmp_path):
    (tmp_path / "m.yaml").write_text("documents: [", encoding="utf-8")
    with pytest.raises(ManifestError):
        load_manifest(tmp_path / "m.yaml")
    with pytest.raises(ManifestError):
        load_manifest(tmp_path / "missing.yaml")


# --- upload path -------------------------------------------------------------------


def _upload_client(tmp_path, monkeypatch, manifest: Path | None):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    if manifest is not None:
        monkeypatch.setenv("RAGGER_MANIFEST_PATH", str(manifest))

    def stub_ingest(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        return IngestPdfResult(
            markdown="# Nagłówek z treści\n\nBody.", pages={1: "Body."}, tables=()
        )

    from ragger.index.memory import MemoryChunkIndexer

    app = create_app()
    client = TestClient(app)
    client.__enter__()
    from conftest import open_ingest_without_bearer

    open_ingest_without_bearer(client)
    state = client.app.state.ragger
    memory = MemoryChunkIndexer()
    state.indexer = memory
    state.worker._indexer = memory  # type: ignore[attr-defined]
    state.worker._ingest = stub_ingest  # type: ignore[method-assign]
    return client, state, memory


def _wait(client, job_id: str) -> None:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if client.get(f"/v1/jobs/{job_id}").json()["status"] in ("completed", "failed"):
            return
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_new_upload_listed_in_manifest_takes_title_and_source_from_it(
    tmp_path, monkeypatch
):
    client, state, memory = _upload_client(
        tmp_path, monkeypatch, _manifest(tmp_path / "m.yaml")
    )
    try:
        up = client.post(
            "/v1/documents",
            files=[("files[]", ("01-slug-pliku.pdf", PDF, "application/pdf"))],
        ).json()["items"][0]
        _wait(client, up["job_id"])
        doc_id = UUID(up["doc_id"])
        assert state.store.document_title(doc_id) == TITLE  # not the heading/slug
        meta = state.store.document_metadata(doc_id)
        assert meta["source_url"] == URL and meta["effective_from"] == "1 czerwca 2023"
        listed = client.get("/v1/documents").json()["items"][0]
        assert listed["title"] == TITLE
    finally:
        client.__exit__(None, None, None)


def test_upload_without_manifest_entry_gets_filename_title_never_content_heading(
    tmp_path, monkeypatch
):
    client, state, _ = _upload_client(
        tmp_path, monkeypatch, _manifest(tmp_path / "m.yaml", sha256="0" * 64)
    )
    try:
        up = client.post(
            "/v1/documents",
            files=[("files[]", ("ingest-ci.pdf", PDF, "application/pdf"))],
        ).json()["items"][0]
        _wait(client, up["job_id"])
        assert state.store.document_title(UUID(up["doc_id"])) == "Ingest ci"
        assert "source_url" not in state.store.document_metadata(UUID(up["doc_id"]))
    finally:
        client.__exit__(None, None, None)


def test_upload_metadata_filter_does_not_erase_manifest_source(tmp_path, monkeypatch):
    client, state, _ = _upload_client(
        tmp_path, monkeypatch, _manifest(tmp_path / "m.yaml")
    )
    try:
        first = client.post(
            "/v1/documents",
            files=[("files[]", ("a.pdf", PDF, "application/pdf"))],
        ).json()["items"][0]
        _wait(client, first["job_id"])
        doc_id = UUID(first["doc_id"])
        state.store.merge_document_metadata(doc_id, {"product": "konto"})
        meta = state.store.document_metadata(doc_id)
        assert meta["product"] == "konto" and meta["source_url"] == URL
    finally:
        client.__exit__(None, None, None)


# --- CLI import-manifest ----------------------------------------------------------


def _env(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("RAGGER_API_KEY_PEPPER", "p" * 40)
    (tmp_path / "sqlite").mkdir(exist_ok=True)


def _add_doc(store: IngestStore, filename: str, content_hash: str) -> UUID:
    doc_id = uuid4()
    store.queue_document(
        doc_id=doc_id,
        job_id=uuid4(),
        batch_id=uuid4(),
        filename=filename,
        title=filename.removesuffix(".pdf"),
        content_hash=content_hash,
        storage_key=f"pdfs/{doc_id}.pdf",
        created_at=datetime.now(UTC),
        group_ids=[],
        metadata={"product": "konto"},
    )
    return doc_id


@pytest.mark.integration
def test_import_manifest_updates_sqlite_and_payload_reports_and_is_idempotent(
    server_url, tmp_path, monkeypatch, capsys
):
    _env(monkeypatch, tmp_path)
    collection = "test_manifest_" + uuid4().hex
    monkeypatch.setenv("QDRANT_URL", server_url)
    monkeypatch.setenv("QDRANT_COLLECTION_ALIAS", collection)
    manifest = _manifest(tmp_path / "m.yaml")
    store = IngestStore(tmp_path / "sqlite" / "ragger.db")
    store.init_schema()
    listed = _add_doc(store, "01-slug.pdf", SHA)
    test_doc = _add_doc(store, "ingest-ci.pdf", "1" * 64)
    own = chunk()
    own = own.model_copy(update={"doc_id": listed})

    async def seed():
        client = AsyncQdrantClient(url=server_url)
        bm25 = PolishBM25(tmp_path / "terms", nlp=tokenizer())
        async with httpx.AsyncClient(transport=openrouter_transport()) as provider:
            index = TextChunkIndexer(
                client, OpenRouterEmbeddings(provider, "fake"), bm25
            )
            index.collection_name = collection
            await index.provision()
            await index.index_chunks([own])
        return client, bm25

    async def search():
        client = AsyncQdrantClient(url=server_url)
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_principal] = lambda: Principal(
            owner_id="alice", group_ids=()
        )
        async with httpx.AsyncClient(transport=openrouter_transport()) as provider:
            index = TextChunkIndexer(
                client, OpenRouterEmbeddings(provider, "fake"), bm25_obj
            )
            index.collection_name = collection
            index.ready = True  # collection already provisioned by the seed step
            app.state.search = SearchPipeline(
                index,
                bm25_obj,
                OpenRouterEmbeddings(provider, "fake"),
                OpenRouterDecisions(provider, "fake"),
            )
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as api:
                response = await api.post("/v1/search", json={"query": "text"})
        await client.close()
        return response.json()

    client, bm25_obj = asyncio.run(seed())
    try:
        capsys.readouterr()
        assert (
            cli_main(
                ["corpus", "import-manifest", "--manifest", str(manifest), "--dry-run"]
            )
            == 0
        )
        dry = capsys.readouterr()
        assert str(listed) in dry.out and "dry run" in dry.err
        assert store.document_title(listed) == "01-slug"  # dry run changes nothing

        assert cli_main(["corpus", "import-manifest", "--manifest", str(manifest)]) == 0
        out = capsys.readouterr()
        assert "matched 1" in out.err and "0 manifest entries without" in out.err
        # documents lacking a manifest entry (e.g. test ingests) are listed
        assert f"no manifest entry: {test_doc}" in out.out
        fresh = IngestStore(tmp_path / "sqlite" / "ragger.db")
        assert fresh.document_title(listed) == TITLE
        assert fresh.document_title(test_doc) == "ingest-ci"  # untouched
        meta = fresh.document_metadata(listed)
        assert meta == {
            "product": "konto",  # additive
            "source_url": URL,
            "source_page": PAGE,
            "effective_from": "1 czerwca 2023",
        }

        body = asyncio.run(search())
        [row] = body["results"]
        assert row["title"] == TITLE and row["source_url"] == URL

        assert cli_main(["corpus", "import-manifest", "--manifest", str(manifest)]) == 0
        again = capsys.readouterr()
        assert "updated 0, already current 1" in again.err
    finally:
        asyncio.run(client.delete_collection(collection))
        asyncio.run(client.close())


def test_import_manifest_rejects_broken_manifest(tmp_path, monkeypatch, capsys):
    _env(monkeypatch, tmp_path)
    (tmp_path / "m.yaml").write_text("not: a manifest", encoding="utf-8")
    assert (
        cli_main(["corpus", "import-manifest", "--manifest", str(tmp_path / "m.yaml")])
        == 2
    )


def test_answer_sources_carry_the_title_and_link_of_the_cited_fragment():
    from test_answer_llm import fragments

    from ragger.answer_llm import AnswerSource

    [fragment] = fragments()
    linked = fragment.model_copy(update={"source_url": URL})
    source = AnswerSource(
        citation=1,
        chunk_id=linked.chunk_id,
        doc_id=linked.doc_id,
        title=linked.title,
        page=linked.page,
        source_url=linked.source_url,
    )
    assert source.source_url == URL and source.title == linked.title


# --- regression: RG-manifest-match ---------------------------------------------------
# Two real entries of dane/PKOBP/manifest.yaml were silently skipped because their link
# text contains a slash, so `import-manifest` called their documents "no manifest entry"
# and `refetch-manifest --file` said "not in manifest".

REAL_ENTRIES = [
    (
        "toip/38-czesc-vii-przelewy-zagraniczne-walutowe.pdf",
        "Część VII. Przelewy zagraniczne/walutowe",
        "d71d2c254a9bae5d09450062b9139308daa932ee1a8b238753fb04ab3b8a0b6e",
    ),
    (
        "produkty/kredyty/kredyt-lub-pozyczka-ze-stala-s--informacje-o-stalej-stopie-"
        "procentowej-kredyt-pozy.pdf",
        "Informacje o stałej stopie procentowej (kredyt/pożyczka 5 lat)",
        "cb05891b8cfe556d07fc658180dbbbfb217604c074e0780d051454ade6cef21f",
    ),
]


@pytest.mark.parametrize(("file", "title", "sha"), REAL_ENTRIES)
def test_title_with_a_slash_is_matched_by_sha256(tmp_path, file, title, sha):
    manifest = _manifest(tmp_path / "m.yaml", file=file, title=title, sha256=sha)
    entry = load_manifest(manifest)[sha]
    assert entry.title == title and entry.file == file


def test_no_manifest_entry_is_skipped_for_a_slash_in_the_title(tmp_path):
    docs = [
        {"file": f, "title": t, "sha256": s, "url": URL, "area": "toip"}
        for f, t, s in REAL_ENTRIES
    ]
    path = tmp_path / "m.yaml"
    path.write_text(yaml.safe_dump({"documents": docs}, allow_unicode=True))
    assert set(load_manifest(path)) == {s for _, _, s in REAL_ENTRIES}
