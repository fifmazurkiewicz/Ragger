"""AUTH-05: ingest catalog + session cookie upload (memberships), API-key ACL."""

from __future__ import annotations

import time
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from test_api_keys import PEPPER
from test_ingest_api import MINIMAL_PDF

from ragger.auth.keys import ApiKeyService
from ragger.db.store import utc_now
from ragger.db.users import UserStore
from ragger.index.memory import MemoryChunkIndexer
from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app

PASSWORD = "correct horse battery"
COOKIE = "ragger_session"


def _cookie(token: str) -> dict[str, str]:
    return {"Cookie": f"{COOKIE}={token}"}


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
def two_bank_sessions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("RAGGER_API_KEY_PEPPER", raising=False)
    path = tmp_path / "auth.sqlite"
    service = ApiKeyService(path, PEPPER)
    store = UserStore(path)
    bank_a = service.create_group("Bank A", slug="bank-a")
    bank_b = service.create_group("Bank B", slug="bank-b")

    def stub_ingest(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        return IngestPdfResult(
            markdown="# Stub\n\nBody.",
            pages={1: "Body."},
            tables=(),
        )

    app = create_app()
    with TestClient(app) as client:
        client.app.state.api_keys = service
        client.app.state.user_store = store
        state = client.app.state.ragger
        memory_index = MemoryChunkIndexer()
        state.indexer = memory_index
        state.worker._indexer = memory_index  # type: ignore[attr-defined]
        state.worker._ingest = stub_ingest  # type: ignore[method-assign]

        def session_user(login: str, group_id: str) -> tuple[str, str]:
            user = store.create_user(login, PASSWORD, "user")
            store.add_member(group_id, user.id)
            return user.id, store.create_session(user.id)

        _, token_a = session_user("alice", bank_a)
        _, token_b = session_user("bob", bank_b)

        def upload_session(name: str, token: str) -> str:
            headers = _cookie(token)
            response = client.post(
                "/v1/documents",
                files=[("files[]", (name, MINIMAL_PDF, "application/pdf"))],
                headers=headers,
            )
            assert response.status_code == 202, response.text
            item = response.json()["items"][0]
            _wait_job(client, UUID(item["job_id"]), headers)
            return item["doc_id"]

        doc_a = upload_session("a.pdf", token_a)
        doc_b = upload_session("b.pdf", token_b)

        yield client, state.store, (token_a, doc_a, bank_a), (token_b, doc_b, bank_b)
    store.close()
    service.close()


def test_catalog_targets_isolate_personal_and_group_documents(
    two_bank_sessions,
) -> None:
    client, store, (token, shared, group), (other_token, foreign_group, _) = (
        two_bank_sessions
    )
    users = client.app.state.user_store
    user = users.user_for_session(token)
    other_user = users.user_for_session(other_token)
    assert user is not None and other_user is not None
    users.add_member(group, other_user.id)

    def private_document(name: str, owner: str, session: str) -> str:
        headers = _cookie(session)
        upload = client.post(
            "/v1/documents",
            files=[("files[]", (name, MINIMAL_PDF, "application/pdf"))],
            headers=headers,
        )
        assert upload.status_code == 202
        item = upload.json()["items"][0]
        _wait_job(client, UUID(item["job_id"]), headers)
        assert store.set_document_groups(UUID(item["doc_id"]), [f"user:{owner}"])
        return item["doc_id"]

    mine = private_document("notes.pdf", user.id, token)
    theirs = private_document("other-notes.pdf", other_user.id, other_token)

    def listed(session: str, **params: str) -> set[str]:
        response = client.get("/v1/documents", params=params, headers=_cookie(session))
        assert response.status_code == 200
        return {item["document"]["doc_id"] for item in response.json()["items"]}

    assert listed(token, target="my") == {mine}
    assert listed(other_token, target="my") == {theirs}
    assert listed(token, target="group") == {shared}
    assert listed(other_token, target="group") == {shared, foreign_group}
    assert listed(token) == {mine, shared}

    assert store.soft_delete_document(UUID(mine), "local", deleted_at=utc_now())
    assert listed(token, target="my") == set()
    assert listed(
        token, target="my", include_deleted="true", q="NOTES", status="completed"
    ) == {mine}
    assert listed(other_token, target="my", include_deleted="true") == {theirs}


def test_session_upload_persists_membership_group_ids(two_bank_sessions) -> None:
    _client, store, (_token_a, doc_a, bank_a), (_token_b, doc_b, bank_b) = (
        two_bank_sessions
    )
    doc_row_a = store.get_document(UUID(doc_a), "local")
    doc_row_b = store.get_document(UUID(doc_b), "local")
    assert doc_row_a is not None and doc_row_a.group_ids == [bank_a]
    assert doc_row_b is not None and doc_row_b.group_ids == [bank_b]


def test_session_catalog_list_hides_foreign_documents(two_bank_sessions) -> None:
    client, _store, (token_a, doc_a, _), (token_b, doc_b, _) = two_bank_sessions

    list_a = client.get("/v1/documents", headers=_cookie(token_a))
    assert list_a.status_code == 200
    ids_a = {i["document"]["doc_id"] for i in list_a.json()["items"]}
    assert ids_a == {doc_a}
    assert doc_b not in ids_a

    list_b = client.get("/v1/documents", headers=_cookie(token_b))
    ids_b = {i["document"]["doc_id"] for i in list_b.json()["items"]}
    assert ids_b == {doc_b}


def test_session_catalog_detail_chunks_ingest_404_for_foreign(
    two_bank_sessions,
) -> None:
    client, _store, (token_a, doc_a, _), (token_b, doc_b, _) = two_bank_sessions

    for foreign_id in (doc_b,):
        assert (
            client.get(
                f"/v1/documents/{foreign_id}", headers=_cookie(token_a)
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/v1/documents/{foreign_id}/chunks", headers=_cookie(token_a)
            ).status_code
            == 404
        )
        assert (
            client.get(
                f"/v1/documents/{foreign_id}/ingest", headers=_cookie(token_a)
            ).status_code
            == 404
        )

    assert (
        client.get(f"/v1/documents/{doc_a}", headers=_cookie(token_a)).status_code
        == 200
    )
    chunks = client.get(f"/v1/documents/{doc_a}/chunks", headers=_cookie(token_a))
    assert chunks.status_code == 200
    assert chunks.json()["items"]

    assert (
        client.get(f"/v1/documents/{doc_a}", headers=_cookie(token_b)).status_code
        == 404
    )


def _upload_to(client: TestClient, token: str, name: str, **form: str):
    return client.post(
        "/v1/documents",
        files=[("files[]", (name, MINIMAL_PDF, "application/pdf"))],
        data=form,
        headers=_cookie(token),
    )


def test_upload_target_owner_is_private_to_the_uploader(two_bank_sessions) -> None:
    client, store, (token_a, _, bank_a), _ = two_bank_sessions
    users = client.app.state.user_store
    mate = users.create_user("carol", PASSWORD, "user")
    users.add_member(bank_a, mate.id)
    token_mate = users.create_session(mate.id)

    response = _upload_to(client, token_a, "mine.pdf", target="owner")
    assert response.status_code == 202, response.text
    item = response.json()["items"][0]
    _wait_job(client, UUID(item["job_id"]), _cookie(token_a))
    doc = store.get_document(UUID(item["doc_id"]), "local")
    assert doc is not None and len(doc.group_ids) == 1
    assert doc.group_ids[0].startswith("user:")
    indexed = client.app.state.ragger.indexer.chunks.values()
    assert {tuple(c.group_ids) for c in indexed if str(c.doc_id) == item["doc_id"]} == {
        tuple(doc.group_ids)
    }
    assert (
        client.get(
            f"/v1/documents/{item['doc_id']}", headers=_cookie(token_a)
        ).status_code
        == 200
    )
    assert (
        client.get(
            f"/v1/documents/{item['doc_id']}", headers=_cookie(token_mate)
        ).status_code
        == 404
    )


def test_upload_target_group_requires_membership(two_bank_sessions) -> None:
    client, store, (token_a, _, bank_a), (_, _, bank_b) = two_bank_sessions
    ok = _upload_to(client, token_a, "g.pdf", group_id=bank_a)
    assert ok.status_code == 202, ok.text
    doc = store.get_document(UUID(ok.json()["items"][0]["doc_id"]), "local")
    assert doc is not None and doc.group_ids == [bank_a]
    denied = _upload_to(client, token_a, "g.pdf", target=f"group:{bank_b}")
    assert denied.status_code == 403
    assert denied.json()["error"] == "target_forbidden"
    assert _upload_to(client, token_a, "g.pdf", target="nowhere").status_code == 422


def test_admin_role_reads_foreign_group_but_cannot_write_to_it(
    two_bank_sessions,
) -> None:
    client, store, _, (_, foreign_doc, bank_b) = two_bank_sessions
    users = client.app.state.user_store
    root = users.create_user("root", PASSWORD, "admin")
    headers = _cookie(users.create_session(root.id))
    url = f"/v1/documents/{foreign_doc}"

    assert client.get(url, headers=headers).status_code == 200
    assert client.get(f"{url}/chunks", headers=headers).json()["items"]
    listed = client.get("/v1/documents", headers=headers).json()["items"]
    assert foreign_doc in {i["document"]["doc_id"] for i in listed}

    upload = client.post(
        "/v1/documents",
        files=[("files[]", ("x.pdf", MINIMAL_PDF, "application/pdf"))],
        data={"group_id": bank_b},
        headers=headers,
    )
    assert upload.status_code == 403 and upload.json()["error"] == "target_forbidden"
    assert client.delete(url, headers=headers).status_code == 404
    doc = store.get_document(UUID(foreign_doc), "local")
    assert doc is not None and doc.deleted_at is None
