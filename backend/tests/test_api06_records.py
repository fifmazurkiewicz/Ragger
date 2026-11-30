"""API-06: POST /v1/records upsert i ingest tekstu."""

from __future__ import annotations

import time
from pathlib import Path
from uuid import UUID

import pytest
from conftest import open_ingest_without_bearer
from fastapi.testclient import TestClient

from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app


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


def test_records_ingest_and_unchanged_on_repeat(client):
    test_client, _ = client
    payload = {
        "records": [
            {
                "external_id": "faq-1",
                "title": "FAQ",
                "text": "Odpowiedź na pytanie o konto.",
            }
        ]
    }
    first = test_client.post("/v1/records", json=payload)
    assert first.status_code == 202
    item = first.json()["items"][0]
    assert item["status"] == "queued"
    job = _wait_job(test_client, UUID(item["job_id"]))
    assert job["status"] == "completed"
    chunks = test_client.get(f"/v1/documents/{item['doc_id']}/chunks")
    assert chunks.status_code == 200
    assert any("konto" in c["text"] for c in chunks.json()["items"])

    second = test_client.post("/v1/records", json=payload)
    assert second.status_code == 202
    again = second.json()["items"][0]
    assert again["status"] == "unchanged"
    assert again["job_id"] is None
    assert again["doc_id"] == item["doc_id"]


def test_records_upsert_new_content_reindexes(client):
    test_client, _ = client
    base = {
        "records": [
            {"external_id": "faq-2", "title": "FAQ 2", "text": "Wersja pierwsza."}
        ]
    }
    first = test_client.post("/v1/records", json=base).json()["items"][0]
    _wait_job(test_client, UUID(first["job_id"]))

    updated = {
        "records": [
            {
                "external_id": "faq-2",
                "title": "FAQ 2",
                "text": "Wersja druga z inną treścią.",
            }
        ]
    }
    second = test_client.post("/v1/records", json=updated).json()["items"][0]
    assert second["status"] == "queued"
    assert second["doc_id"] == first["doc_id"]
    _wait_job(test_client, UUID(second["job_id"]))
    texts = [
        c["text"]
        for c in test_client.get(f"/v1/documents/{second['doc_id']}/chunks").json()[
            "items"
        ]
    ]
    assert any("druga" in t for t in texts)
    assert not any("pierwsza" in t for t in texts)
