"""D-122: GET /v1/chunks/{id} — ACL jak /v1/search; treść poza ACL nie wycieka."""

from __future__ import annotations

import hashlib
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from test_api_keys import PEPPER

from ragger.auth.keys import ApiKeyService
from ragger.contracts.chunks import Chunk
from ragger.index.memory import MemoryChunkIndexer
from ragger.main import create_app


def _bearer(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


def _chunk(
    *,
    group_ids: tuple[str, ...],
    owner_id: str = "owner-a",
    text: str = "Treść chunka ACL.",
) -> Chunk:
    title = "Doc ACL"
    return Chunk(
        chunk_id=uuid4(),
        doc_id=uuid4(),
        title=title,
        page=1,
        page_end=None,
        section=None,
        path=title,
        kind="text",
        text=text,
        content_hash=hashlib.sha256(text.encode()).hexdigest(),
        owner_id=owner_id,
        group_ids=group_ids,
    )


@pytest.fixture()
def chunk_acl(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    service = ApiKeyService(tmp_path / "auth.sqlite", PEPPER)
    group_a = service.create_group("Bank A", slug="bank-a")
    group_b = service.create_group("Bank B", slug="bank-b")
    service.create_application("App A", [group_a])
    service.create_application("App B", [group_b])
    key_a = service.create_key(app_name="App A", group_ids=[group_a], scopes=["read"])
    key_b = service.create_key(app_name="App B", group_ids=[group_b], scopes=["read"])

    memory = MemoryChunkIndexer()
    own = _chunk(group_ids=(group_a,), text="Sekret grupy A")
    foreign = _chunk(group_ids=(group_b,), text="Sekret grupy B")
    memory.chunks[own.chunk_id] = own
    memory.chunks[foreign.chunk_id] = foreign
    memory._doc_searchable[own.doc_id] = True
    memory._doc_searchable[foreign.doc_id] = True

    app = create_app()
    with TestClient(app) as client:
        client.app.state.api_keys = service
        client.app.state.ragger.indexer = memory
        yield client, key_a, key_b, own, foreign
    service.close()


def test_get_chunk_returns_text_for_own_group(chunk_acl):
    client, key_a, _, own, _ = chunk_acl
    response = client.get(f"/v1/chunks/{own.chunk_id}", headers=_bearer(key_a.key))
    assert response.status_code == 200
    body = response.json()
    assert body["chunk_id"] == str(own.chunk_id)
    assert body["text"] == "Sekret grupy A"
    assert body["title"] == "Doc ACL"
    assert "Sekret grupy A" not in (response.headers.get("x-trace-id") or "")


def test_get_chunk_foreign_group_is_404_without_text(chunk_acl, caplog):
    client, key_a, _, _, foreign = chunk_acl
    response = client.get(f"/v1/chunks/{foreign.chunk_id}", headers=_bearer(key_a.key))
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"
    assert "Sekret grupy B" not in response.text
    assert "Sekret grupy B" not in caplog.text


def test_get_chunk_requires_auth_when_keys_configured(chunk_acl):
    client, _, _, own, _ = chunk_acl
    response = client.get(f"/v1/chunks/{own.chunk_id}")
    assert response.status_code == 401


def test_get_chunk_unknown_id_is_404(chunk_acl):
    client, key_a, _, _, _ = chunk_acl
    missing = UUID(int=0)
    response = client.get(f"/v1/chunks/{missing}", headers=_bearer(key_a.key))
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"


def test_get_chunk_local_mode_without_pepper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("RAGGER_API_KEY_PEPPER", raising=False)
    memory = MemoryChunkIndexer()
    chunk = _chunk(group_ids=(), owner_id="local", text="Lokalny chunk")
    memory.chunks[chunk.chunk_id] = chunk
    memory._doc_searchable[chunk.doc_id] = True
    app = create_app()
    with TestClient(app) as client:
        client.app.state.api_keys = None
        client.app.state.ragger.indexer = memory
        response = client.get(f"/v1/chunks/{chunk.chunk_id}")
    assert response.status_code == 200
    assert response.json()["text"] == "Lokalny chunk"
