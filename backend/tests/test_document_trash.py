"""ING-10: kosz, przywracanie, purge."""

from __future__ import annotations

import asyncio
import time
from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from ragger.db.store import TRASH_RETENTION_DAYS, utc_now
from ragger.ingest.docling import IngestPdfResult
from ragger.ingest.trash import purge_expired_trash
from ragger.main import create_app
from ragger.storage import pdf_storage_path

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


def _wait_job(client: TestClient, job_id: UUID, *, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"/v1/jobs/{job_id}")
        assert response.status_code == 200
        body = response.json()
        if body["status"] in ("completed", "failed"):
            return body
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def _upload_one(test_client: TestClient) -> tuple[UUID, UUID]:
    response = test_client.post(
        "/v1/documents",
        files=[("files[]", ("doc.pdf", MINIMAL_PDF, "application/pdf"))],
    )
    assert response.status_code == 202
    item = response.json()["items"][0]
    return UUID(item["doc_id"]), UUID(item["job_id"])


def test_soft_delete_hides_chunks_and_allows_restore(client):
    test_client, state = client
    doc_id, job_id = _upload_one(test_client)
    _wait_job(test_client, job_id)

    chunks = test_client.get(f"/v1/documents/{doc_id}/chunks")
    assert chunks.status_code == 200

    soft = test_client.delete(f"/v1/documents/{doc_id}")
    assert soft.status_code == 200
    assert soft.json()["doc_id"] == str(doc_id)
    assert soft.json()["deleted_at"].endswith("Z")

    in_trash = test_client.get(f"/v1/documents/{doc_id}/chunks")
    assert in_trash.status_code == 409
    assert in_trash.json()["error"] == "document_in_trash"

    again = test_client.delete(f"/v1/documents/{doc_id}")
    assert again.status_code == 409

    restored = test_client.post(f"/v1/documents/{doc_id}/restore")
    assert restored.status_code == 200
    assert restored.json()["restored"] is True

    chunks2 = test_client.get(f"/v1/documents/{doc_id}/chunks")
    assert chunks2.status_code == 200


def test_purge_removes_row_pdf_and_memory_chunks(client):
    test_client, state = client
    doc_id, job_id = _upload_one(test_client)
    _wait_job(test_client, job_id)
    assert pdf_storage_path(state.settings, doc_id).is_file()
    assert state.indexer.chunks  # type: ignore[attr-defined]

    test_client.delete(f"/v1/documents/{doc_id}")
    purge = test_client.delete(f"/v1/documents/{doc_id}", params={"purge": "true"})
    assert purge.status_code == 204
    assert not pdf_storage_path(state.settings, doc_id).is_file()
    assert not any(c.doc_id == doc_id for c in state.indexer.chunks.values())  # type: ignore[attr-defined]
    assert test_client.get(f"/v1/documents/{doc_id}/chunks").status_code == 404


def test_expired_trash_purged(client):
    _test_client, state = client
    doc_id = uuid4()
    old = utc_now() - timedelta(days=TRASH_RETENTION_DAYS + 1)
    state.store.queue_document(
        doc_id=doc_id,
        job_id=uuid4(),
        batch_id=uuid4(),
        filename="gone.pdf",
        title="gone",
        content_hash="a" * 64,
        storage_key=f"pdfs/{doc_id}.pdf",
        created_at=old,
    )
    from ragger.storage import write_pdf

    write_pdf(state.settings, doc_id, MINIMAL_PDF)
    state.store.soft_delete_document(doc_id, "local", deleted_at=old)
    assert pdf_storage_path(state.settings, doc_id).is_file()

    count = asyncio.run(purge_expired_trash(state))
    assert count == 1
    assert not pdf_storage_path(state.settings, doc_id).is_file()
    assert not state.store.document_owned_by(doc_id, "local")
