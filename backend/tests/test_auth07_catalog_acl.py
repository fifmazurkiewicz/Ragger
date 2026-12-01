"""AUTH-07: katalog dokumentów i chunki — ACL grup klucza API (poza search)."""

from __future__ import annotations

import time
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from test_api_keys import PEPPER
from test_ingest_api import MINIMAL_PDF

from ragger.auth.keys import ApiKeyService
from ragger.index.memory import MemoryChunkIndexer
from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app


def _bearer(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


def _wait_job(client: TestClient, job_id: UUID, headers: dict[str, str]) -> None:
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        response = client.get(f"/v1/jobs/{job_id}", headers=headers)
        assert response.status_code == 200
        body = response.json()
        if body["status"] in ("completed", "failed"):
            assert body["status"] == "completed"
            return
        time.sleep(0.02)
    raise AssertionError("job did not complete")


@pytest.fixture()
def two_group_catalog(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    service = ApiKeyService(tmp_path / "auth.sqlite", PEPPER)
    group_a = service.create_group("Bank A", slug="bank-a")
    group_b = service.create_group("Bank B", slug="bank-b")
    service.create_application("App A", [group_a])
    service.create_application("App B", [group_b])
    key_a = service.create_key(app_name="App A", group_ids=[group_a], scopes=["read"])
    key_b = service.create_key(app_name="App B", group_ids=[group_b], scopes=["read"])
    write_a = service.create_key(
        app_name="App A", group_ids=[group_a], scopes=["read", "write"]
    )
    write_b = service.create_key(
        app_name="App B", group_ids=[group_b], scopes=["read", "write"]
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

        def upload(name: str, write_key: str) -> str:
            headers = _bearer(write_key)
            response = client.post(
                "/v1/documents",
                files=[("files[]", (name, MINIMAL_PDF, "application/pdf"))],
                headers=headers,
            )
            assert response.status_code == 202
            item = response.json()["items"][0]
            _wait_job(client, UUID(item["job_id"]), headers)
            return item["doc_id"]

        doc_a = upload("a.pdf", write_a.key)
        doc_b = upload("b.pdf", write_b.key)
        assert state.store.set_document_groups(UUID(doc_a), [group_a])
        assert state.store.set_document_groups(UUID(doc_b), [group_b])

        yield (
            client,
            (key_a, doc_a, group_a),
            (key_b, doc_b, group_b),
            (write_a, write_b),
        )
    service.close()


def test_catalog_list_hides_foreign_group_documents(two_group_catalog):
    client, (key_a, doc_a, _), (key_b, doc_b, _), _ = two_group_catalog

    list_a = client.get("/v1/documents", headers=_bearer(key_a.key))
    assert list_a.status_code == 200
    ids_a = {i["document"]["doc_id"] for i in list_a.json()["items"]}
    assert ids_a == {doc_a}
    assert doc_b not in ids_a

    list_b = client.get("/v1/documents", headers=_bearer(key_b.key))
    ids_b = {i["document"]["doc_id"] for i in list_b.json()["items"]}
    assert ids_b == {doc_b}


def test_catalog_detail_and_chunks_are_404_for_foreign_group(two_group_catalog):
    client, (key_a, doc_a, _), (key_b, doc_b, _), _ = two_group_catalog

    for foreign_id in (doc_b,):
        detail = client.get(f"/v1/documents/{foreign_id}", headers=_bearer(key_a.key))
        assert detail.status_code == 404
        assert (
            client.get(
                f"/v1/documents/{foreign_id}/chunks", headers=_bearer(key_a.key)
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/v1/documents/{foreign_id}/ingest", headers=_bearer(key_a.key)
            ).status_code
            == 404
        )

    own = client.get(f"/v1/documents/{doc_a}", headers=_bearer(key_a.key))
    assert own.status_code == 200
    chunks = client.get(f"/v1/documents/{doc_a}/chunks", headers=_bearer(key_a.key))
    assert chunks.status_code == 200
    assert chunks.json()["items"]

    foreign_detail = client.get(f"/v1/documents/{doc_a}", headers=_bearer(key_b.key))
    assert foreign_detail.status_code == 404


def test_catalog_key_has_only_its_group_target(two_group_catalog):
    client, (key, shared, _), *_ = two_group_catalog
    headers = _bearer(key.key)
    private = client.get("/v1/documents", params={"target": "my"}, headers=headers)
    assert private.status_code == 200
    assert private.json()["items"] == []
    group = client.get("/v1/documents", params={"target": "group"}, headers=headers)
    assert group.status_code == 200
    assert [i["document"]["doc_id"] for i in group.json()["items"]] == [shared]


def test_foreign_writer_cannot_touch_document_or_its_jobs(two_group_catalog):
    """F2: trash, restore, purge and job routes follow the same rule as the catalog —
    a foreign group's document and its ingest jobs are 404, never acted upon."""
    client, (key_a, doc_a, _), _, (write_a, write_b) = two_group_catalog
    detail = client.get(f"/v1/documents/{doc_a}", headers=_bearer(key_a.key))
    job_id = detail.json()["version_history"][-1]["job_id"]
    foreign = _bearer(write_b.key)

    for method, path in (
        ("GET", f"/v1/jobs/{job_id}"),
        ("GET", f"/v1/jobs/{job_id}/events"),
        ("POST", f"/v1/jobs/{job_id}/cancel"),
        ("DELETE", f"/v1/documents/{doc_a}"),
        ("DELETE", f"/v1/documents/{doc_a}?purge=true"),
        ("POST", f"/v1/documents/{doc_a}/restore"),
    ):
        response = client.request(method, path, headers=foreign)
        assert response.status_code == 404, (method, path, response.text)
        assert response.json()["error"] == "not_found"

    own = _bearer(write_a.key)
    assert client.get(f"/v1/jobs/{job_id}", headers=own).status_code == 200
    assert client.get(f"/v1/documents/{doc_a}", headers=own).status_code == 200
    assert client.delete(f"/v1/documents/{doc_a}", headers=own).status_code == 200
    assert client.post(f"/v1/documents/{doc_a}/restore", headers=own).status_code == 200


def test_records_caller_still_reads_its_own_job(two_group_catalog):
    """Review regression: /v1/records documents have no groups (outside the ACL rule,
    docs/acl.md); the job ACL must not turn the caller's own record job into a 404."""
    client, _, _, (write_a, _) = two_group_catalog
    own = _bearer(write_a.key)
    posted = client.post(
        "/v1/records",
        json={"records": [{"external_id": "faq-1", "title": "T", "text": "Body."}]},
        headers=own,
    )
    assert posted.status_code == 200, posted.text
    job_id = posted.json()["items"][0]["job_id"]
    job = client.get(f"/v1/jobs/{job_id}", headers=own)
    assert job.status_code == 200 and job.json()["status"] == "completed"
