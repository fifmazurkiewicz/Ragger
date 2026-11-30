"""API-07: kontrakt ingestu (R0) — scenariusze z docs/ingest-api.md i roadmap API-07."""

from __future__ import annotations

import time
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app

MINIMAL_PDF = b"%PDF-1.4\n% fake minimal\n"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))

    def stub_ingest(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        return IngestPdfResult(
            markdown="# Stub\n\nBody.",
            pages={1: "Body."},
            tables=(),
        )

    from ragger.index.memory import MemoryChunkIndexer

    app = create_app()
    with TestClient(app) as test_client:
        from conftest import open_ingest_without_bearer

        open_ingest_without_bearer(test_client)
        state = test_client.app.state.ragger
        memory_index = MemoryChunkIndexer()
        state.indexer = memory_index
        state.worker._indexer = memory_index  # type: ignore[attr-defined]
        state.worker._ingest = stub_ingest  # type: ignore[method-assign]
        yield test_client, state


def _wait_job(client: TestClient, job_id: UUID, *, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/v1/jobs/{job_id}")
        assert response.status_code == 200
        if response.json()["status"] in ("completed", "failed"):
            return
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_api07_mixed_batch_invalid_pdf_does_not_block_valid_file(client):
    """Błędny plik w paczce: rejected; pozostałe pliki nadal queued (D-95)."""
    test_client, _ = client
    files = [
        ("files[]", ("ok.pdf", MINIMAL_PDF, "application/pdf")),
        ("files[]", ("bad.txt", b"not pdf", "text/plain")),
    ]
    response = test_client.post("/v1/documents", files=files)
    assert response.status_code == 202
    items = response.json()["items"]
    assert items[0]["status"] == "queued"
    assert items[1]["status"] == "rejected"
    assert items[1]["error"]["error"] == "invalid_pdf"


def test_api07_trash_hides_document_from_catalog_and_chunks(client):
    """Kosz: brak w domyślnym katalogu; chunki niedostępne (409)."""
    test_client, _ = client
    upload = test_client.post(
        "/v1/documents",
        files=[("files[]", ("doc.pdf", MINIMAL_PDF, "application/pdf"))],
    )
    doc_id = upload.json()["items"][0]["doc_id"]
    job_id = upload.json()["items"][0]["job_id"]
    _wait_job(test_client, UUID(job_id))

    assert test_client.get("/v1/documents").json()["items"]
    assert test_client.delete(f"/v1/documents/{doc_id}").status_code == 200

    assert test_client.get("/v1/documents").json()["items"] == []
    chunks = test_client.get(f"/v1/documents/{doc_id}/chunks")
    assert chunks.status_code == 409
    assert chunks.json()["error"] == "document_in_trash"


def test_api07_trash_and_restore_toggle_index_searchable_flag(client):
    """Kosz oznacza dokument niewidoczny w indeksie; restore bez re-ingestu."""
    test_client, state = client
    upload = test_client.post(
        "/v1/documents",
        files=[("files[]", ("doc.pdf", MINIMAL_PDF, "application/pdf"))],
    )
    doc_id = UUID(upload.json()["items"][0]["doc_id"])
    _wait_job(test_client, UUID(upload.json()["items"][0]["job_id"]))

    searchable = state.indexer._doc_searchable  # type: ignore[attr-defined]
    assert searchable.get(doc_id, True) is True

    test_client.delete(f"/v1/documents/{doc_id}")
    assert searchable[doc_id] is False

    test_client.post(f"/v1/documents/{doc_id}/restore")
    assert searchable[doc_id] is True
