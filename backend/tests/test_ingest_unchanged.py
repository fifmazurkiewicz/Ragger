"""ING-09 (slice): same name + same content as an active, ingested document."""

from __future__ import annotations

import time
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app

PDF_A = b"%PDF-1.4\n% content A\n"
PDF_B = b"%PDF-1.4\n% content B\n"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))

    def stub_ingest(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        return IngestPdfResult(
            markdown="# Title\n\nParagraph.", pages={1: "Paragraph."}, tables=()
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
    return response.json()["items"]


def wait_completed(test_client, job_id: str) -> None:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        status = test_client.get(f"/v1/jobs/{UUID(job_id)}").json()["status"]
        if status in ("completed", "failed"):
            return
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def catalog_ids(test_client) -> list[str]:
    items = test_client.get("/v1/documents").json()["items"]
    return [i["document"]["doc_id"] for i in items]


def test_same_file_again_is_unchanged_and_creates_nothing(client):
    test_client, state = client
    first = upload(test_client, ("a.pdf", PDF_A))[0]
    wait_completed(test_client, first["job_id"])
    second = upload(test_client, ("a.pdf", PDF_A))[0]
    assert second == {
        "filename": "a.pdf",
        "status": "unchanged",
        "doc_id": first["doc_id"],
    }
    assert catalog_ids(test_client) == [first["doc_id"]]
    assert len(state.indexer.chunks) == 1  # not re-indexed


def test_other_name_same_content_is_a_new_document(client):
    test_client, _ = client
    first = upload(test_client, ("a.pdf", PDF_A))[0]
    wait_completed(test_client, first["job_id"])
    second = upload(test_client, ("other.pdf", PDF_A))[0]
    assert second["status"] == "queued" and second["doc_id"] != first["doc_id"]


def test_same_name_other_content_reuses_doc_id(client):
    test_client, _ = client
    first = upload(test_client, ("a.pdf", PDF_A))[0]
    wait_completed(test_client, first["job_id"])
    second = upload(test_client, ("a.pdf", PDF_B))[0]
    assert second["status"] == "queued"
    assert second["doc_id"] == first["doc_id"]
    assert second["version"] == 2


def test_trashed_document_does_not_count(client):
    test_client, _ = client
    first = upload(test_client, ("a.pdf", PDF_A))[0]
    wait_completed(test_client, first["job_id"])
    assert test_client.delete(f"/v1/documents/{first['doc_id']}").status_code == 200
    again = upload(test_client, ("a.pdf", PDF_A))[0]
    assert again["status"] == "queued" and again["doc_id"] != first["doc_id"]


def test_failed_ingest_is_retried_not_skipped(client):
    test_client, state = client
    state.worker._ingest = lambda pdf, *, ocr=False: (_ for _ in ()).throw(  # type: ignore[method-assign]
        RuntimeError("synthetic parse failure")
    )
    first = upload(test_client, ("a.pdf", PDF_A))[0]
    wait_completed(test_client, first["job_id"])
    assert test_client.get(f"/v1/jobs/{first['job_id']}").json()["status"] == "failed"
    again = upload(test_client, ("a.pdf", PDF_A))[0]
    assert again["status"] == "queued"
    assert again["doc_id"] == first["doc_id"]


def test_mixed_batch_keeps_order_and_each_status(client):
    test_client, _ = client
    done = upload(test_client, ("a.pdf", PDF_A))[0]
    wait_completed(test_client, done["job_id"])
    items = upload(
        test_client,
        ("a.pdf", PDF_A),  # unchanged
        ("new.pdf", PDF_B),  # queued
        ("bad.txt", b"nope"),  # rejected
    )
    assert [i["status"] for i in items] == ["unchanged", "queued", "rejected"]
    assert [i["filename"] for i in items] == ["a.pdf", "new.pdf", "bad.txt"]


def test_unchanged_still_requires_a_valid_pdf(client):
    test_client, _ = client
    first = upload(test_client, ("a.pdf", PDF_A))[0]
    wait_completed(test_client, first["job_id"])
    fake = upload(test_client, ("a.pdf", b"not a pdf"))[0]
    assert fake["status"] == "rejected"
