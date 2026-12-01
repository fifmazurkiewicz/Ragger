"""ING-09: POST dedup by filename reuses doc_id for a new version."""

from __future__ import annotations

import time
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app

PDF_A = b"%PDF-1.4\n% version A\n"
PDF_B = b"%PDF-1.4\n% version B\n"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))

    def stub_ingest(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        return IngestPdfResult(
            markdown="# Title\n\nParagraph A.", pages={1: "Paragraph A."}, tables=()
        )

    from conftest import open_ingest_without_bearer

    from ragger.index.memory import MemoryChunkIndexer

    app = create_app()
    with TestClient(app) as test_client:
        open_ingest_without_bearer(test_client)
        state = test_client.app.state.ragger
        index = MemoryChunkIndexer()
        state.indexer = index
        state.worker._indexer = index  # type: ignore[attr-defined]
        state.worker._ingest = stub_ingest  # type: ignore[method-assign]
        yield test_client, state


def upload(test_client, name: str, body: bytes):
    response = test_client.post(
        "/v1/documents",
        files=[("files[]", (name, body, "application/pdf"))],
    )
    assert response.status_code == 202
    return response.json()["items"][0]


def wait_completed(test_client, job_id: str) -> None:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        status = test_client.get(f"/v1/jobs/{UUID(job_id)}").json()["status"]
        if status in ("completed", "failed"):
            return
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_post_same_name_reuses_doc_id(client):
    test_client, state = client
    first = upload(test_client, "doc.pdf", PDF_A)
    wait_completed(test_client, first["job_id"])
    doc_id = first["doc_id"]

    state.worker._ingest = lambda pdf, *, ocr=False: IngestPdfResult(  # type: ignore[method-assign]
        markdown="# Title\n\nParagraph B.",
        pages={1: "Paragraph B."},
        tables=(),
    )
    second = upload(test_client, "doc.pdf", PDF_B)
    assert second["doc_id"] == doc_id
    assert second["status"] == "queued"
    assert second["version"] == 2
    assert second["replaces_version"] == 1

    catalog = test_client.get("/v1/documents").json()["items"]
    assert len(catalog) == 1
    assert catalog[0]["document"]["doc_id"] == doc_id


def test_post_same_name_while_ingest_busy_is_rejected(client):
    test_client, state = client

    async def noop_enqueue(_job_id):
        return None

    state.worker.enqueue = noop_enqueue  # type: ignore[method-assign]
    first = upload(test_client, "doc.pdf", PDF_A)
    second = test_client.post(
        "/v1/documents",
        files=[("files[]", ("doc.pdf", PDF_B, "application/pdf"))],
    )
    assert second.status_code == 202
    item = second.json()["items"][0]
    assert item["status"] == "rejected"
    assert item["error"]["error"] == "document_not_ready"


def test_get_document_includes_version_history(client):
    test_client, _ = client
    first = upload(test_client, "doc.pdf", PDF_A)
    wait_completed(test_client, first["job_id"])
    detail = test_client.get(f"/v1/documents/{first['doc_id']}").json()
    assert detail["version"] == 1
    assert detail["version_history"] == [
        {
            "version": 1,
            "job_id": first["job_id"],
            "ingested_at": detail["version_history"][0]["ingested_at"],
        }
    ]
    second = upload(test_client, "doc.pdf", PDF_B)
    wait_completed(test_client, second["job_id"])
    detail2 = test_client.get(f"/v1/documents/{first['doc_id']}").json()
    assert detail2["version"] == 2
    assert len(detail2["version_history"]) == 2