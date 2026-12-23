"""D-142: every document has at least one group; groupless ones are only reported."""

from __future__ import annotations

import logging
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.exceptions import HTTPException
from fastapi.testclient import TestClient

from ragger.api.ingest import _upload_groups
from ragger.auth.keys import Principal
from ragger.index.memory import MemoryChunkIndexer
from ragger.ingest.docling import IngestPdfResult
from ragger.ingest.group_audit import report_documents_without_group
from ragger.main import create_app

MINIMAL_PDF = b"%PDF-1.4\n% fake minimal\n"


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    app = create_app()
    with TestClient(app) as test_client:
        from conftest import open_ingest_without_bearer

        open_ingest_without_bearer(test_client)
        state = test_client.app.state.ragger
        index = MemoryChunkIndexer()
        state.indexer = index
        state.worker._indexer = index  # type: ignore[attr-defined]
        state.worker._ingest = lambda pdf, *, ocr=False: IngestPdfResult(  # type: ignore[method-assign]
            markdown="# Stub\n\nBody.", pages={1: "Body."}, tables=()
        )
        yield test_client, state


def _upload(test_client: TestClient, **data) -> dict:
    response = test_client.post(
        "/v1/documents",
        files=[("files[]", ("doc.pdf", MINIMAL_PDF, "application/pdf"))],
        data=data,
    )
    assert response.status_code == 202
    return response.json()["items"][0]


def _key(groups: set[str]) -> Principal:
    return Principal(
        kind="api_key",
        id="k1",
        owner_id=None,
        group_ids=frozenset(groups),
        scopes=frozenset({"write"}),
    )


def test_key_without_groups_cannot_upload_by_default():
    with pytest.raises(HTTPException) as exc:
        _upload_groups(_key(set()), None, None)
    assert exc.value.status_code == 422
    assert exc.value.detail["error"] == "group_required"


def test_default_groups_of_the_key_are_used_when_no_target_is_sent():
    assert _upload_groups(_key({"pko", "bank"}), None, None) == ["bank", "pko"]


def test_local_upload_gets_the_local_group_not_an_empty_list(client):
    test_client, state = client
    item = _upload(test_client)
    assert state.store.document_groups(UUID(item["doc_id"])) == ("local",)


def test_empty_group_target_is_rejected_and_nothing_is_stored(client):
    test_client, state = client
    response = test_client.post(
        "/v1/documents",
        files=[("files[]", ("doc.pdf", MINIMAL_PDF, "application/pdf"))],
        data={"target": '{"kind":"group","group_ids":[]}'},
    )
    assert response.status_code == 422
    assert state.store.document_ids() == []


def test_restore_of_a_groupless_document_is_refused(client):
    test_client, state = client
    doc_id = UUID(_upload(test_client)["doc_id"])
    state.store._conn.execute(  # legacy row: groups emptied behind the API
        "UPDATE documents SET group_ids = '[]' WHERE doc_id = ?", (str(doc_id),)
    )
    assert test_client.delete(f"/v1/documents/{doc_id}").status_code == 200
    response = test_client.post(f"/v1/documents/{doc_id}/restore")
    assert response.status_code == 422
    assert response.json()["error"] == "group_required"


def test_groups_cannot_be_cleared(client):
    test_client, state = client
    doc_id = UUID(_upload(test_client)["doc_id"])
    with pytest.raises(ValueError):
        state.store.set_document_groups(doc_id, [])
    assert state.store.document_groups(doc_id) == ("local",)


def test_report_lists_active_groupless_documents_and_deletes_nothing(
    client, caplog: pytest.LogCaptureFixture
):
    test_client, state = client
    grouped = UUID(_upload(test_client)["doc_id"])
    assert report_documents_without_group(state.store) == []
    state.store._conn.execute(
        "UPDATE documents SET group_ids = '[]' WHERE doc_id = ?", (str(grouped),)
    )
    with caplog.at_level(logging.WARNING, logger="ragger.ingest.group_audit"):
        assert report_documents_without_group(state.store) == [str(grouped)]
    assert "count=1" in caplog.text and str(grouped) in caplog.text
    assert state.store.document_ids() == [grouped]
