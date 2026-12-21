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
    test_client, state = client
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
    assert {chunk.title for chunk in state.indexer.chunks.values()} == {"A"}

    test_client.delete(f"/v1/documents/{doc_id}")
    assert test_client.get("/v1/documents").json()["items"] == []
    trash_view = test_client.get("/v1/documents", params={"include_deleted": "true"})
    assert len(trash_view.json()["items"]) == 1
    assert trash_view.json()["items"][0]["document"]["deleted_at"] is not None


def test_get_document_metadata(client):
    test_client, _ = client
    upload = test_client.post(
        "/v1/documents",
        files=[
            (
                "files[]",
                (
                    "b.pdf",
                    MINIMAL_PDF + b"\n/Title (Czytelny tytul)",
                    "application/pdf",
                ),
            )
        ],
    )
    doc_id = upload.json()["items"][0]["doc_id"]
    detail = test_client.get(f"/v1/documents/{doc_id}")
    assert detail.status_code == 200
    assert detail.json()["document"]["filename"] == "b.pdf"
    assert detail.json()["title"] == "Czytelny tytul"
    assert detail.json()["created_at"].endswith("Z")
    assert detail.json()["updated_at"].endswith("Z")
    assert detail.json()["document"]["updated_at"] == detail.json()["updated_at"]
    # Worker działa w tle: w chwili odczytu job może być w dowolnym
    # etapie poza "failed".
    assert detail.json()["ingest_status"] in (
        "queued",
        "parsing",
        "chunking",
        "indexing",
        "completed",
    )
    assert test_client.get(f"/v1/documents/{uuid4()}").status_code == 404


def _upload_and_wait(test_client: TestClient, name: str) -> str:
    upload = test_client.post(
        "/v1/documents",
        files=[("files[]", (name, MINIMAL_PDF, "application/pdf"))],
    )
    item = upload.json()["items"][0]
    _wait_job(test_client, UUID(item["job_id"]))
    return item["doc_id"]


def test_catalog_q_filters_by_filename_case_insensitive(client):
    test_client, _ = client
    alpha = _upload_and_wait(test_client, "Alpha-Regulamin.pdf")
    _upload_and_wait(test_client, "beta.pdf")

    hit = test_client.get("/v1/documents", params={"q": "regul"})
    assert hit.status_code == 200
    assert [i["document"]["doc_id"] for i in hit.json()["items"]] == [alpha]

    miss = test_client.get("/v1/documents", params={"q": "nie-ma"})
    assert miss.json()["items"] == []


def test_catalog_status_filters_by_ingest_status(client):
    test_client, _ = client
    _upload_and_wait(test_client, "a.pdf")
    _upload_and_wait(test_client, "b.pdf")

    done = test_client.get("/v1/documents", params={"status": "completed"})
    assert len(done.json()["items"]) == 2
    failed = test_client.get("/v1/documents", params={"status": "failed"})
    assert failed.json()["items"] == []


def test_catalog_rejects_unknown_status(client):
    test_client, _ = client
    response = test_client.get("/v1/documents", params={"status": "bogus"})
    assert response.status_code == 422
    assert response.json()["error"] == "validation_error"


def test_catalog_filters_combine_with_trash(client):
    test_client, _ = client
    doc_id = _upload_and_wait(test_client, "gamma.pdf")
    test_client.delete(f"/v1/documents/{doc_id}")

    active = test_client.get("/v1/documents", params={"q": "gamma"})
    assert active.json()["items"] == []
    trash = test_client.get(
        "/v1/documents",
        params={"q": "gamma", "status": "completed", "include_deleted": "true"},
    )
    assert [i["document"]["doc_id"] for i in trash.json()["items"]] == [doc_id]


def test_local_catalog_targets_distinguish_private_and_group(client):
    test_client, state = client
    mine = _upload_and_wait(test_client, "personal.pdf")
    shared = _upload_and_wait(test_client, "group.pdf")
    assert state.store.set_document_groups(UUID(shared), ["bank-a"])
    for target, expected in (("my", mine), ("group", shared)):
        response = test_client.get("/v1/documents", params={"target": target})
        assert response.status_code == 200
        assert [i["document"]["doc_id"] for i in response.json()["items"]] == [expected]


def test_catalog_rejects_unknown_target(client):
    test_client, _ = client
    response = test_client.get("/v1/documents", params={"target": "unknown"})
    assert response.status_code == 422
    assert response.json()["error"] == "validation_error"


def test_content_heading_never_replaces_title_but_file_metadata_wins(client):
    test_client, state = client
    ids = {}
    for name, body in (
        ("karta-kredytowa--regulamin.pdf", MINIMAL_PDF),
        ("inny-plik.pdf", MINIMAL_PDF + b"/Title (Tytul z metadanych)"),
    ):
        response = test_client.post(
            "/v1/documents", files={"files[]": (name, body, "application/pdf")}
        )
        assert response.status_code in (200, 202), response.text
        item = response.json()["items"][0]
        _wait_job(test_client, UUID(item["job_id"]))
        ids[name] = UUID(item["doc_id"])
    assert state.store.document_title(ids["karta-kredytowa--regulamin.pdf"]) == (
        "Karta kredytowa — regulamin"  # humanized slug, not the "# Stub" heading
    )
    assert state.store.document_title(ids["inny-plik.pdf"]) == "Tytul z metadanych"
