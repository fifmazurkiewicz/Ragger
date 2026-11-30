"""API-06 (thin): POST /v1/records — indeksowanie rekordów bez pliku."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from ragger.index.memory import MemoryChunkIndexer
from ragger.main import create_app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    app = create_app()
    with TestClient(app) as test_client:
        from conftest import open_ingest_without_bearer

        open_ingest_without_bearer(test_client)
        state = test_client.app.state.ragger
        state.indexer = MemoryChunkIndexer()
        yield test_client, state


def rec(external_id="faq-1", title="Opłaty", text="Opłata za przelew wynosi 5 zł."):
    return {"external_id": external_id, "title": title, "text": text}


def post(test_client, *records):
    return test_client.post("/v1/records", json={"records": list(records)})


def test_record_is_indexed_as_one_chunk_visible_in_catalog(client):
    test_client, state = client
    response = post(test_client, rec())
    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["status"] == "indexed" and item["external_id"] == "faq-1"
    chunks = [
        c for c in state.indexer.chunks.values() if str(c.doc_id) == item["doc_id"]
    ]
    assert len(chunks) == 1
    assert chunks[0].text == "Opłata za przelew wynosi 5 zł."
    assert chunks[0].title == "Opłaty" and chunks[0].group_ids == ()
    listed = test_client.get("/v1/documents").json()["items"]
    assert [d["document"]["doc_id"] for d in listed] == [item["doc_id"]]
    assert listed[0]["ingest_status"] == "completed"


def test_same_record_twice_is_unchanged_and_does_not_reindex(client):
    test_client, state = client
    first = post(test_client, rec()).json()["items"][0]
    state.indexer.fail = True  # a second index call would now fail with 503
    second = post(test_client, rec())
    assert second.status_code == 200
    item = second.json()["items"][0]
    assert item["status"] == "unchanged"
    assert item["doc_id"] == first["doc_id"] and item["job_id"] == first["job_id"]


def test_changed_text_upserts_same_document_and_replaces_chunk(client):
    test_client, state = client
    first = post(test_client, rec()).json()["items"][0]
    second = post(test_client, rec(text="Opłata wynosi 7 zł.")).json()["items"][0]
    assert second["status"] == "indexed" and second["doc_id"] == first["doc_id"]
    chunks = [
        c for c in state.indexer.chunks.values() if str(c.doc_id) == first["doc_id"]
    ]
    assert [c.text for c in chunks] == ["Opłata wynosi 7 zł."]
    assert len(test_client.get("/v1/documents").json()["items"]) == 1


def test_index_failure_is_503_and_retry_reindexes(client):
    test_client, state = client
    state.indexer.fail = True
    failed = post(test_client, rec())
    assert failed.status_code == 503
    doc = test_client.get("/v1/documents").json()["items"][0]
    assert doc["ingest_status"] == "failed"
    state.indexer.fail = False
    retry = post(test_client, rec())
    assert retry.json()["items"][0]["status"] == "indexed"
    assert retry.json()["items"][0]["doc_id"] == doc["document"]["doc_id"]
    assert (
        test_client.get("/v1/documents").json()["items"][0]["ingest_status"]
        == "completed"
    )


def test_trashed_record_is_409_without_side_effects(client):
    test_client, state = client
    first = post(test_client, rec()).json()["items"][0]
    assert test_client.delete(f"/v1/documents/{first['doc_id']}").status_code == 200
    before = dict(state.indexer.chunks)
    response = post(test_client, rec("faq-2", "Inne", "Inny tekst"), rec(text="zmiana"))
    assert response.status_code == 409
    assert response.json()["error"] == "document_in_trash"
    assert state.indexer.chunks == before  # nothing from the batch was written
    assert len(test_client.get("/v1/documents").json()["items"]) == 0


@pytest.mark.parametrize(
    "body",
    [
        {"records": []},
        {"records": [rec(), rec()]},  # duplicate external_id
        {"records": [rec(title="/abs")]},
        {"records": [rec(text="")]},
        {"records": [{**rec(), "metadata": {"a": "b"}}]},  # not persisted yet
        {"records": [rec(external_id=" ")]},
    ],
)
def test_invalid_requests_are_422_and_write_nothing(client, body):
    test_client, state = client
    assert test_client.post("/v1/records", json=body).status_code == 422
    assert state.indexer.chunks == {}
    assert test_client.get("/v1/documents").json()["items"] == []


def test_purge_removes_record_and_allows_recreate(client):
    test_client, state = client
    first = post(test_client, rec()).json()["items"][0]
    assert test_client.delete(f"/v1/documents/{first['doc_id']}").status_code == 200
    assert (
        test_client.delete(f"/v1/documents/{first['doc_id']}", params={"purge": "true"})
    ).status_code == 204
    again = post(test_client, rec()).json()["items"][0]
    assert again["status"] == "indexed" and again["doc_id"] != first["doc_id"]
    UUID(again["doc_id"])
