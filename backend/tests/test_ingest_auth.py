"""API-04: Bearer on ingest when api_keys is configured."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_api_keys import PEPPER
from test_ingest_api import MINIMAL_PDF

from ragger.auth.keys import ApiKeyService
from ragger.index.memory import MemoryChunkIndexer
from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app


@pytest.fixture()
def authenticated_ingest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("RAGGER_API_KEY_PEPPER", raising=False)
    service = ApiKeyService(tmp_path / "auth.sqlite", PEPPER)
    gid = service.create_group("ingest-docs", slug="ingest-docs")
    service.create_application("IngestApp", [gid])
    read_key = service.create_key(
        app_name="IngestApp", group_ids=[gid], scopes=["read"]
    )
    write_key = service.create_key(
        app_name="IngestApp", group_ids=[gid], scopes=["write"]
    )

    def stub_ingest(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        return IngestPdfResult(
            markdown="# Stub\n\nBody.",
            pages={1: "Body."},
            tables=(),
        )

    app = create_app()
    with TestClient(app) as client:
        client.app.state.api_keys = service
        state = client.app.state.ragger
        memory_index = MemoryChunkIndexer()
        state.indexer = memory_index
        state.worker._indexer = memory_index  # type: ignore[attr-defined]
        state.worker._ingest = stub_ingest  # type: ignore[method-assign]
        yield client, read_key, write_key
    service.close()


def test_ingest_open_without_api_key_service(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("RAGGER_API_KEY_PEPPER", raising=False)
    with TestClient(create_app()) as client:
        from conftest import open_ingest_without_bearer

        open_ingest_without_bearer(client)
        assert client.app.state.api_keys is None
        files = [("files[]", ("x.pdf", MINIMAL_PDF, "application/pdf"))]
        response = client.post("/v1/documents", files=files)
        assert response.status_code == 202


@pytest.mark.parametrize(
    "headers,expected",
    [
        (None, 401),
        ({}, 401),
        ({"Authorization": "Bearer invalid"}, 401),
    ],
)
def test_ingest_upload_requires_bearer_when_auth_configured(
    authenticated_ingest, headers, expected
):
    client, _read, _write = authenticated_ingest
    files = [("files[]", ("x.pdf", MINIMAL_PDF, "application/pdf"))]
    response = client.post("/v1/documents", files=files, headers=headers or {})
    assert response.status_code == expected
    if expected == 401:
        assert response.headers["www-authenticate"] == "Bearer"


def test_ingest_read_key_cannot_upload(authenticated_ingest):
    client, read_key, _write = authenticated_ingest
    files = [("files[]", ("x.pdf", MINIMAL_PDF, "application/pdf"))]
    response = client.post(
        "/v1/documents",
        files=files,
        headers={"Authorization": f"Bearer {read_key.key}"},
    )
    assert response.status_code == 403
    assert response.json()["error"] == "insufficient_scope"


def test_ingest_write_key_can_upload_and_read_key_can_poll(authenticated_ingest):
    client, read_key, write_key = authenticated_ingest
    files = [("files[]", ("x.pdf", MINIMAL_PDF, "application/pdf"))]
    upload = client.post(
        "/v1/documents",
        files=files,
        headers={"Authorization": f"Bearer {write_key.key}"},
    )
    assert upload.status_code == 202
    job_id = upload.json()["items"][0]["job_id"]
    bearer_read = {"Authorization": f"Bearer {read_key.key}"}
    job = client.get(f"/v1/jobs/{job_id}", headers=bearer_read)
    assert job.status_code == 200
    finished = job.json()
    if finished["status"] != "completed":
        import time

        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            finished = client.get(
                f"/v1/jobs/{job_id}", headers=bearer_read
            ).json()
            if finished["status"] in ("completed", "failed"):
                break
            time.sleep(0.02)
    assert finished["status"] == "completed"
    doc_id = finished["doc_id"]
    chunks = client.get(
        f"/v1/documents/{doc_id}/chunks",
        headers=bearer_read,
    )
    assert chunks.status_code == 200
    assert chunks.json()["items"]