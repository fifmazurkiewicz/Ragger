"""ING-08: per-job ingest step trace on JobStatus."""

from __future__ import annotations

import time
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from ragger.ingest.docling import IngestPdfResult
from ragger.ingest.trace import page_text_warnings
from ragger.main import create_app

MINIMAL_PDF = b"%PDF-1.4\n% fake minimal\n"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))

    def stub_ingest(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        return IngestPdfResult(
            markdown="# Stub title\n\nParagraph on page one.",
            pages={1: "Paragraph on page one.", 2: "x"},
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


def test_completed_job_exposes_ingest_trace(client: TestClient) -> None:
    response = client.post(
        "/v1/documents",
        files=[("files[]", ("doc.pdf", MINIMAL_PDF, "application/pdf"))],
    )
    job_id = response.json()["items"][0]["job_id"]
    job = _wait_job(client, UUID(job_id))
    trace = job.get("trace")
    assert trace is not None
    stages = [step["stage"] for step in trace["steps"]]
    assert stages == ["parsing", "chunking", "indexing"]
    parsing = trace["steps"][0]
    assert parsing["duration_ms"] >= 0
    assert parsing["metrics"]["pages"] == 2
    assert parsing["metrics"]["chunks"] is None
    assert trace["steps"][-1]["metrics"]["chunks"] >= 1


def test_page_text_warnings_helper() -> None:
    assert page_text_warnings({1: "long enough text", 2: "also fine"}) == ()
    warned = page_text_warnings({1: "tiny", 2: "ok content"})
    assert len(warned) == 1
    assert warned[0].startswith("pages_without_text:")
