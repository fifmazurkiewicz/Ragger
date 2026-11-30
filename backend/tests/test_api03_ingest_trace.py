"""API-03: GET /v1/documents/{doc_id}/ingest."""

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
            markdown="# Stub\n\nParagraph.",
            pages={1: "Paragraph."},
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
        yield test_client


def _wait_job(client: TestClient, job_id: UUID) -> None:
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        body = client.get(f"/v1/jobs/{job_id}").json()
        if body["status"] in ("completed", "failed"):
            return
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_document_ingest_returns_latest_trace(client: TestClient) -> None:
    upload = client.post(
        "/v1/documents",
        files=[("files[]", ("doc.pdf", MINIMAL_PDF, "application/pdf"))],
    )
    doc_id = upload.json()["items"][0]["doc_id"]
    job_id = upload.json()["items"][0]["job_id"]
    _wait_job(client, UUID(job_id))

    response = client.get(f"/v1/documents/{doc_id}/ingest")
    assert response.status_code == 200
    body = response.json()
    assert body["doc_id"] == doc_id
    assert body["job_id"] == job_id
    assert body["status"] == "completed"
    assert body["trace"] is not None
    assert [s["stage"] for s in body["trace"]["steps"]] == [
        "parsing",
        "chunking",
        "indexing",
    ]


def test_document_ingest_unknown_doc_is_404(client: TestClient) -> None:
    assert client.get(f"/v1/documents/{uuid4()}/ingest").status_code == 404
