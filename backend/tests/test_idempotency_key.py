"""API-03: Idempotency-Key on POST /v1/documents."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ragger.db.store import IngestStore
from ragger.index.memory import MemoryChunkIndexer
from ragger.main import create_app

PDF_A = b"%PDF-1.4\n% content A\n"
PDF_B = b"%PDF-1.4\n% content B\n"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    from conftest import open_ingest_without_bearer

    app = create_app()
    with TestClient(app) as test_client:
        open_ingest_without_bearer(test_client)
        state = test_client.app.state.ragger
        index = MemoryChunkIndexer()
        state.indexer = index
        state.worker._indexer = index  # type: ignore[attr-defined]
        yield test_client, state


def post(test_client, *files, key=None):
    headers = {} if key is None else {"Idempotency-Key": key}
    return test_client.post(
        "/v1/documents",
        headers=headers,
        files=[("files[]", (name, body, "application/pdf")) for name, body in files],
    )


def doc_count(test_client) -> int:
    return len(test_client.get("/v1/documents").json()["items"])


def test_same_key_and_files_replays_the_first_result_without_new_jobs(client):
    test_client, _ = client
    first = post(test_client, ("a.pdf", PDF_A), key="req-1")
    again = post(test_client, ("a.pdf", PDF_A), key="req-1")
    assert first.status_code == again.status_code == 202
    assert again.json() == first.json()
    assert "idempotency-replayed" not in first.headers
    assert again.headers["Idempotency-Replayed"] == "true"
    assert doc_count(test_client) == 1


def test_same_key_with_other_files_is_rejected_and_creates_nothing(client):
    test_client, _ = client
    post(test_client, ("a.pdf", PDF_A), key="req-1")
    clash = post(test_client, ("a.pdf", PDF_B), key="req-1")
    assert clash.status_code == 422
    assert clash.json()["error"] == "idempotency_key_reuse"
    assert doc_count(test_client) == 1


@pytest.mark.parametrize(
    "second",
    [
        [("b.pdf", PDF_A)],  # same content, other name
        [("a.pdf", PDF_A), ("b.pdf", PDF_B)],  # extra file
    ],
    ids=["other name", "extra file"],
)
def test_fingerprint_covers_names_and_the_whole_batch(client, second):
    test_client, _ = client
    post(test_client, ("a.pdf", PDF_A), key="req-1")
    assert post(test_client, *second, key="req-1").status_code == 422


def test_different_keys_are_independent(client):
    test_client, _ = client
    one = post(test_client, ("a.pdf", PDF_A), key="k1").json()
    two = post(test_client, ("b.pdf", PDF_B), key="k2").json()
    assert one["batch_id"] != two["batch_id"] and doc_count(test_client) == 2


def test_rejections_are_replayed_too(client):
    test_client, _ = client
    first = post(test_client, ("bad.txt", b"nope"), key="req-bad")
    again = post(test_client, ("bad.txt", b"nope"), key="req-bad")
    assert first.json()["items"][0]["status"] == "rejected"
    assert again.json() == first.json() and doc_count(test_client) == 0


@pytest.mark.parametrize("key", ["", "a" * 256, "has space", "tab\tkey"])
def test_malformed_key_is_422_and_creates_nothing(client, key):
    test_client, _ = client
    response = post(test_client, ("a.pdf", PDF_A), key=key)
    assert response.status_code == 422 and doc_count(test_client) == 0


def test_without_a_key_nothing_is_stored(client):
    test_client, state = client
    post(test_client, ("a.pdf", PDF_A))
    count = state.store._conn.execute("SELECT COUNT(*) FROM idempotency_keys")
    assert count.fetchone()[0] == 0


def test_expired_key_is_treated_as_new(client):
    test_client, state = client
    first = post(test_client, ("a.pdf", PDF_A), key="req-1").json()
    # The ingest worker shares this connection from another thread: write through
    # the store's lock (_run_tx), never execute()+commit() directly.
    state.store._run_tx(
        lambda: state.store._conn.execute(
            "UPDATE idempotency_keys SET created_at = '2000-01-01T00:00:00.000000Z'"
        )
    )
    again = post(test_client, ("c.pdf", PDF_B), key="req-1")  # other files: not a clash
    assert again.status_code == 202 and again.json()["batch_id"] != first["batch_id"]
    assert "idempotency-replayed" not in again.headers


def test_keys_are_scoped_per_owner(tmp_path: Path):
    store = IngestStore(tmp_path / "db.sqlite")
    store.init_schema()
    store.save_idempotent("api_key:a", "shared", "f" * 64, '{"owner": "a"}')
    assert store.get_idempotent("api_key:a", "shared") == ("f" * 64, '{"owner": "a"}')
    assert store.get_idempotent("api_key:b", "shared") is None
    assert store.get_idempotent("api_key:a", "other") is None
    store.close()
