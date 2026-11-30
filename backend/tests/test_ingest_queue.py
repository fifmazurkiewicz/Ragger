"""ING-11: parallel ingest (2), cancel, queue position."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from ragger.ingest.docling import IngestPdfResult
from ragger.ingest.worker import MAX_PARALLEL_JOBS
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


def _upload(test_client: TestClient, name: str) -> UUID:
    response = test_client.post(
        "/v1/documents",
        files=[("files[]", (name, MINIMAL_PDF, "application/pdf"))],
    )
    return UUID(response.json()["items"][0]["job_id"])


def _wait_until(
    test_client: TestClient, job_id: UUID, *statuses: str, timeout: float = 5.0
) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        body = test_client.get(f"/v1/jobs/{job_id}").json()
        if body["status"] in statuses:
            return body
        time.sleep(0.02)
    raise AssertionError(f"job {job_id} stuck, last={body}")  # type: ignore[possibly-undefined]


def test_cancel_queued_job(client) -> None:
    test_client, state = client
    gate = threading.Event()

    def blocked(_pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        gate.wait(timeout=5)
        return IngestPdfResult(
            markdown="# T\n\nBody",
            pages={1: "Body"},
            tables=(),
        )

    state.worker._ingest = blocked  # type: ignore[method-assign]
    jobs = [_upload(test_client, f"hold-{i}.pdf") for i in range(3)]
    third = _wait_until(test_client, jobs[2], "queued", timeout=3.0)
    assert third["queue_position"] == 1
    cancel = test_client.post(f"/v1/jobs/{jobs[2]}/cancel")
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "failed"
    assert cancel.json()["error_code"] == "cancelled"
    gate.set()
    for job_id in jobs[:2]:
        _wait_until(test_client, job_id, "completed")


def test_cancel_active_job_during_parsing(client) -> None:
    test_client, state = client
    ingest_hold = threading.Event()

    def hold_parse(_pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        ingest_hold.wait(timeout=5)
        return IngestPdfResult(
            markdown="# T\n\nBody",
            pages={1: "Body"},
            tables=(),
        )

    state.worker._ingest = hold_parse  # type: ignore[method-assign]
    job_id = _upload(test_client, "active.pdf")
    _wait_until(test_client, job_id, "parsing")
    cancel = test_client.post(f"/v1/jobs/{job_id}/cancel")
    assert cancel.status_code == 200
    assert cancel.json()["cancel_requested"] is True
    ingest_hold.set()
    final = _wait_until(test_client, job_id, "failed")
    assert final["error_code"] == "cancelled"


def test_two_jobs_run_in_parallel(client) -> None:
    test_client, state = client
    assert MAX_PARALLEL_JOBS == 2
    gate = threading.Event()
    active = threading.Lock()
    concurrent = {"max": 0, "now": 0}

    def slow(_pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        with active:
            concurrent["now"] += 1
            concurrent["max"] = max(concurrent["max"], concurrent["now"])
        try:
            gate.wait(timeout=5)
            return IngestPdfResult(
                markdown="# T\n\nBody",
                pages={1: "Body"},
                tables=(),
            )
        finally:
            with active:
                concurrent["now"] -= 1

    state.worker._ingest = slow  # type: ignore[method-assign]
    jobs = [_upload(test_client, f"p{i}.pdf") for i in range(3)]
    time.sleep(0.15)
    assert concurrent["max"] >= 2
    gate.set()
    for job_id in jobs:
        _wait_until(test_client, job_id, "completed")
