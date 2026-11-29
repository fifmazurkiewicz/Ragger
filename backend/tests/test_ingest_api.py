"""ING-01 API + worker (bez Qdrant; fake indeks w pamięci)."""

from __future__ import annotations

import json
import threading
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
            markdown="# Stub title\n\nParagraph on page one.",
            pages={1: "Paragraph on page one."},
            tables=(),
        )

    app = create_app()
    with TestClient(app) as test_client:
        state = test_client.app.state.ragger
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


def test_upload_mixed_batch_returns_202(client):
    test_client, _state = client
    files = [
        ("files[]", ("good.pdf", MINIMAL_PDF, "application/pdf")),
        ("files[]", ("bad.txt", b"not a pdf", "text/plain")),
    ]
    response = test_client.post("/v1/documents", files=files)
    assert response.status_code == 202
    payload = response.json()
    assert len(payload["items"]) == 2
    assert payload["items"][0]["status"] == "queued"
    assert payload["items"][1]["status"] == "rejected"
    assert payload["items"][1]["error"]["error"] == "invalid_pdf"


def test_upload_missing_files_is_422(client):
    test_client, _ = client
    response = test_client.post("/v1/documents", files=[])
    assert response.status_code == 422


def test_worker_completes_and_chunks_list(client):
    test_client, state = client
    gate = threading.Event()

    def paused_ingest(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        gate.wait(timeout=5)
        return IngestPdfResult(
            markdown="# Stub title\n\nParagraph on page one.",
            pages={1: "Paragraph on page one."},
            tables=(),
        )

    state.worker._ingest = paused_ingest  # type: ignore[method-assign]
    response = test_client.post(
        "/v1/documents",
        files=[("files[]", ("doc.pdf", MINIMAL_PDF, "application/pdf"))],
    )
    job_id = response.json()["items"][0]["job_id"]
    doc_id = response.json()["items"][0]["doc_id"]

    early = test_client.get(f"/v1/documents/{doc_id}/chunks")
    assert early.status_code == 409
    assert early.json()["error"] == "document_not_ready"

    gate.set()
    job = _wait_job(test_client, UUID(job_id))
    assert job["status"] == "completed"
    assert job["chunks_count"] >= 1
    stored = list(state.settings.pdfs_dir().glob("*.pdf"))
    assert len(stored) == 1
    assert stored[0].name == f"{doc_id}.pdf"

    listed = test_client.get(f"/v1/documents/{doc_id}/chunks")
    assert listed.status_code == 200
    assert listed.json()["doc_id"] == doc_id
    assert listed.json()["items"]


def test_corrupt_pdf_job_failed_not_missing(client, tmp_path: Path):
    test_client, state = client

    def broken(_pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        raise ValueError("corrupt")

    state.worker._ingest = broken  # type: ignore[method-assign]
    response = test_client.post(
        "/v1/documents",
        files=[("files[]", ("broken.pdf", MINIMAL_PDF, "application/pdf"))],
    )
    job_id = UUID(response.json()["items"][0]["job_id"])
    job = _wait_job(test_client, job_id)
    assert job["status"] == "failed"
    assert job["error_code"] == "parse_failed"
    again = test_client.get(f"/v1/jobs/{job_id}")
    assert again.status_code == 200


def test_job_sse_snapshot_and_terminal(client):
    test_client, _ = client
    response = test_client.post(
        "/v1/documents",
        files=[("files[]", ("sse.pdf", MINIMAL_PDF, "application/pdf"))],
    )
    job_id = response.json()["items"][0]["job_id"]
    with test_client.stream("GET", f"/v1/jobs/{job_id}/events") as stream:
        chunks = b"".join(stream.iter_bytes())
    text = chunks.decode()
    assert text.startswith("event: status\n")
    frames = text.strip().split("\n\n")
    payloads = []
    for frame in frames:
        if frame.startswith(":"):
            continue
        data_line = next(
            line for line in frame.split("\n") if line.startswith("data: ")
        )
        payloads.append(json.loads(data_line.removeprefix("data: ")))
    assert payloads[-1]["status"] == "completed"
    assert all(p["job_id"] == job_id for p in payloads)


def test_unknown_job_and_document_404(client):
    test_client, _ = client
    missing = uuid4()
    assert test_client.get(f"/v1/jobs/{missing}").status_code == 404
    assert test_client.get(f"/v1/documents/{missing}/chunks").status_code == 404


def test_index_retry_is_idempotent(client):
    import asyncio
    import hashlib

    from ragger.contracts.chunks import Chunk

    _test_client, state = client
    indexer = state.indexer
    doc_id = uuid4()
    text = "repeatable chunk body"
    chunk = Chunk(
        chunk_id=uuid4(),
        doc_id=doc_id,
        title="T",
        page=1,
        page_end=None,
        section=None,
        path="T",
        kind="text",
        text=text,
        content_hash=hashlib.sha256(text.encode()).hexdigest(),
        owner_id="local",
        group_ids=(),
    )

    async def scenario() -> None:
        await indexer.index_chunks([chunk])
        await indexer.index_chunks([chunk])

    asyncio.run(scenario())
    assert len(indexer.chunks) == 1
