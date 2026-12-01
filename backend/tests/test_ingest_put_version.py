"""ING-09 thin: PUT /v1/documents/{doc_id} keeps doc_id and swaps chunks."""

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


def upload(test_client, *files):
    response = test_client.post(
        "/v1/documents",
        files=[("files[]", (name, body, "application/pdf")) for name, body in files],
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


def put_version(test_client, doc_id: str, name: str, body: bytes):
    return test_client.put(
        f"/v1/documents/{doc_id}",
        files=[("file", (name, body, "application/pdf"))],
    )


def test_put_keeps_doc_id_and_swaps_chunks(client):
    test_client, state = client
    first = upload(test_client, ("doc.pdf", PDF_A))
    wait_completed(test_client, first["job_id"])
    doc_id = first["doc_id"]
    uid = UUID(doc_id)
    assert len([c for c in state.indexer.chunks.values() if c.doc_id == uid]) == 1

    state.worker._ingest = lambda pdf, *, ocr=False: IngestPdfResult(  # type: ignore[method-assign]
        markdown="# Title\n\nParagraph B.",
        pages={1: "Paragraph B."},
        tables=(),
    )
    response = put_version(test_client, doc_id, "doc.pdf", PDF_B)
    assert response.status_code == 202
    payload = response.json()
    assert payload == {
        "doc_id": doc_id,
        "status": "queued",
        "job_id": payload["job_id"],
        "version": 2,
        "replaces_version": 1,
    }
    wait_completed(test_client, payload["job_id"])

    catalog = test_client.get("/v1/documents").json()["items"]
    assert [i["document"]["doc_id"] for i in catalog] == [doc_id]
    chunks = [c for c in state.indexer.chunks.values() if c.doc_id == UUID(doc_id)]
    assert len(chunks) == 1
    assert "Paragraph B." in chunks[0].text


def test_put_same_bytes_is_unchanged(client):
    test_client, state = client
    first = upload(test_client, ("doc.pdf", PDF_A))
    wait_completed(test_client, first["job_id"])
    response = put_version(test_client, first["doc_id"], "doc.pdf", PDF_A)
    assert response.status_code == 202
    assert response.json() == {
        "doc_id": first["doc_id"],
        "status": "unchanged",
    }
    assert state.store.completed_job_count(UUID(first["doc_id"])) == 1


def test_put_rejects_while_ingest_running(client):
    test_client, state = client

    async def noop_enqueue(_job_id):
        return None

    state.worker.enqueue = noop_enqueue  # type: ignore[method-assign]
    first = upload(test_client, ("doc.pdf", PDF_A))
    assert test_client.get(f"/v1/jobs/{first['job_id']}").json()["status"] == "queued"
    response = put_version(test_client, first["doc_id"], "doc.pdf", PDF_B)
    assert response.status_code == 409
    assert response.json()["error"] == "document_not_ready"


def test_put_unknown_doc_is_404(client):
    test_client, _ = client
    response = put_version(test_client, str(UUID(int=0)), "x.pdf", PDF_A)
    assert response.status_code == 404
