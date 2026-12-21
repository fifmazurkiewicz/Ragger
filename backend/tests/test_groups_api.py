"""RG-groups-service-api: service-key group lifecycle and abuse boundaries."""

from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from ragger.auth.keys import ApiKeyService
from ragger.contracts.chunks import Chunk
from ragger.index.memory import MemoryChunkIndexer
from ragger.main import create_app

PEPPER = "test-pepper-0123456789abcdef0123456789abcdef"


def _bearer(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


@pytest.fixture()
def groups_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    with TestClient(create_app()) as client:
        service = ApiKeyService(tmp_path / "groups.sqlite", PEPPER)
        client.app.state.api_keys = service
        state = client.app.state.ragger
        index = MemoryChunkIndexer()
        state.indexer = index
        state.worker._indexer = index  # type: ignore[attr-defined]
        try:
            yield client, service, state, index
        finally:
            service.close()


def test_key_without_groups_scope_gets_403(groups_env) -> None:
    client, service, *_ = groups_env
    group_id = service.create_group("seed", slug="seed")
    key = service.create_key(
        app_name="plain", group_ids=[group_id], scopes=["read", "write"]
    )

    for method, path in (
        ("get", "/v1/groups"),
        ("post", "/v1/groups"),
        ("delete", f"/v1/groups/{group_id}"),
    ):
        kwargs = {"json": {"slug": "new", "name": "New"}} if method == "post" else {}
        response = getattr(client, method)(path, headers=_bearer(key.key), **kwargs)
        assert response.status_code == 403
        assert response.json()["error"] == "insufficient_scope"


def test_key_lists_creates_and_cannot_see_or_delete_foreign_group(groups_env) -> None:
    client, service, *_ = groups_env
    own = service.create_group("own", slug="own")
    foreign = service.create_group("foreign", slug="foreign")
    key = service.create_key(app_name="app", group_ids=[own], scopes=["read", "groups"])
    service.create_key(app_name="other", group_ids=[foreign], scopes=["read", "groups"])
    headers = _bearer(key.key)

    listed = client.get("/v1/groups", headers=headers)
    assert listed.status_code == 200
    assert [item["group_id"] for item in listed.json()["items"]] == [own]

    denied = client.delete(f"/v1/groups/{foreign}", headers=headers)
    assert denied.status_code == 404
    assert denied.json()["error"] == "group_not_found"
    assert service.get_group_row(foreign) is not None

    created = client.post(
        "/v1/groups",
        headers=headers,
        json={"slug": "new-group", "name": "New group"},
    )
    assert created.status_code == 201
    assert service.key_has_group(key.key_id, "new-group")


def test_group_limit_is_enforced(groups_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, service, *_ = groups_env
    first = service.create_group("first", slug="first")
    key = service.create_key(app_name="limited", group_ids=[first], scopes=["groups"])
    monkeypatch.setattr("ragger.auth.keys.MAX_GROUPS_PER_KEY", 1)

    response = client.post(
        "/v1/groups",
        headers=_bearer(key.key),
        json={"slug": "over-limit", "name": "Over limit"},
    )
    assert response.status_code == 409
    assert response.json()["error"] == "group_limit_exceeded"
    assert service.get_group_row("over-limit") is None


def test_delete_group_purges_documents_and_memory_chunks(groups_env) -> None:
    client, service, state, index = groups_env
    group_id = service.create_group("delete me", slug="delete-me")
    key = service.create_key(
        app_name="deleter", group_ids=[group_id], scopes=["read", "groups"]
    )
    doc_id, job_id, batch_id, chunk_id = (uuid4() for _ in range(4))
    state.store.queue_document(
        doc_id=doc_id,
        job_id=job_id,
        batch_id=batch_id,
        filename="group.pdf",
        title="Group",
        content_hash="0" * 64,
        storage_key=f"{doc_id}.pdf",
        created_at=datetime.now(UTC),
        group_ids=[group_id],
    )
    text = "group content"
    chunk = Chunk(
        chunk_id=chunk_id,
        doc_id=doc_id,
        title="Group",
        page=1,
        page_end=None,
        section=None,
        path="Group",
        kind="text",
        text=text,
        content_hash=hashlib.sha256(text.encode()).hexdigest(),
        owner_id="local",
        group_ids=(group_id,),
    )
    asyncio.run(index.index_chunks([chunk]))

    deleted = client.delete(f"/v1/groups/{group_id}", headers=_bearer(key.key))
    assert deleted.status_code == 204
    assert state.store.document_ids_for_group(group_id) == []
    assert index.chunks == {}
    assert service.get_group_row(group_id) is None
    audit = service._conn.execute(  # noqa: SLF001 - persisted audit assertion
        "SELECT event, actor FROM group_audit WHERE group_id = ? ORDER BY id",
        (group_id,),
    ).fetchall()
    assert [(row["event"], row["actor"]) for row in audit] == [
        ("group_created", "admin"),
        ("group_deleted", key.key_id),
    ]


def test_index_failure_keeps_group_and_documents_for_retry(groups_env) -> None:
    client, service, state, index = groups_env
    group_id = service.create_group("keep", slug="keep")
    key = service.create_key(app_name="k", group_ids=[group_id], scopes=["groups"])
    doc_id = uuid4()
    state.store.queue_document(
        doc_id=doc_id,
        job_id=uuid4(),
        batch_id=uuid4(),
        filename="g.pdf",
        title="G",
        content_hash="0" * 64,
        storage_key=f"{doc_id}.pdf",
        created_at=datetime.now(UTC),
        group_ids=[group_id],
    )
    index.fail = True

    response = client.delete(f"/v1/groups/{group_id}", headers=_bearer(key.key))

    assert response.status_code == 503
    assert service.get_group_row(group_id) is not None
    assert state.store.document_ids_for_group(group_id) == [doc_id]


def test_admin_delete_group_cascades(groups_env) -> None:
    client, service, state, _index = groups_env
    group_id = service.create_group("adm", slug="adm")
    doc_id = uuid4()
    state.store.queue_document(
        doc_id=doc_id,
        job_id=uuid4(),
        batch_id=uuid4(),
        filename="a.pdf",
        title="A",
        content_hash="0" * 64,
        storage_key=f"{doc_id}.pdf",
        created_at=datetime.now(UTC),
        group_ids=[group_id],
    )
    from ragger.auth.session import require_admin_session

    client.app.dependency_overrides[require_admin_session] = lambda: None
    try:
        assert client.delete("/v1/admin/groups/adm").status_code == 204
        assert client.delete("/v1/admin/groups/adm").status_code == 404
    finally:
        client.app.dependency_overrides.clear()
    assert state.store.document_ids_for_group(group_id) == []


@pytest.mark.integration
def test_qdrant_group_purge_removes_chunks_from_search(server_url) -> None:
    from qdrant_client import AsyncQdrantClient
    from qdrant_client import models as m
    from test_qdrant import chunk, vectors

    from ragger.qdrant import Principal, QdrantIndex

    async def scenario() -> None:
        client = AsyncQdrantClient(url=server_url)
        index = QdrantIndex(client, collection_name="test_grp_" + uuid4().hex)
        doomed = chunk("local", ("doomed",))
        try:
            await index.provision()
            await client.upsert(
                index.collection_name,
                [
                    m.PointStruct(
                        id=str(doomed.chunk_id),
                        payload=doomed.model_dump(mode="json"),
                        vector={"dense": vectors().dense, "sparse": vectors().sparse},
                    )
                ],
                wait=True,
            )
            app = Principal(owner_id=None, group_ids=("doomed",), kind="api_key")

            async def hits() -> int:
                pts = await index.query(
                    principal=app, vector=vectors().dense, using="dense"
                )
                return len(pts)

            assert await hits() == 1
            await index.delete_document_chunks(doomed.doc_id)
            assert await hits() == 0
        finally:
            await client.delete_collection(index.collection_name)
            await client.close()

    asyncio.run(scenario())
