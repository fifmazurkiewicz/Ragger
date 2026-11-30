"""API-03 (thin): katalog GET /v1/documents."""

from __future__ import annotations

import time
from pathlib import Path
from uuid import UUID, uuid4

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


def test_catalog_lists_active_and_respects_trash(client):
    test_client, _state = client
    empty = test_client.get("/v1/documents")
    assert empty.status_code == 200
    assert empty.json()["items"] == []

    upload = test_client.post(
        "/v1/documents",
        files=[("files[]", ("a.pdf", MINIMAL_PDF, "application/pdf"))],
    )
    doc_id = upload.json()["items"][0]["doc_id"]
    job_id = upload.json()["items"][0]["job_id"]
    _wait_job(test_client, UUID(job_id))

    listed = test_client.get("/v1/documents")
    assert len(listed.json()["items"]) == 1
    item = listed.json()["items"][0]
    assert item["document"]["doc_id"] == doc_id
    assert item["ingest_status"] == "completed"
    assert item["job_id"] == job_id

    test_client.delete(f"/v1/documents/{doc_id}")
    assert test_client.get("/v1/documents").json()["items"] == []
    trash_view = test_client.get("/v1/documents", params={"include_deleted": "true"})
    assert len(trash_view.json()["items"]) == 1
    assert trash_view.json()["items"][0]["document"]["deleted_at"] is not None


def test_get_document_metadata(client):
    test_client, _ = client
    upload = test_client.post(
        "/v1/documents",
        files=[("files[]", ("b.pdf", MINIMAL_PDF, "application/pdf"))],
    )
    doc_id = upload.json()["items"][0]["doc_id"]
    detail = test_client.get(f"/v1/documents/{doc_id}")
    assert detail.status_code == 200
    assert detail.json()["document"]["filename"] == "b.pdf"
    assert detail.json()["ingest_status"] in ("queued", "completed")
    assert test_client.get(f"/v1/documents/{uuid4()}").status_code == 404
