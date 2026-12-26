"""Poprawki usuwania dokumentów: odpięcie od grupy, kosz w trakcie indeksowania,
błąd indeksu przy usuwaniu. Warstwa analizy: tests/test_analyze_reindex.py.

Oczekiwania z docs/ingest-api.md (sekcja „Usuwanie i odpinanie”) i z zasady D-142
(dokument zawsze ma grupę); bez płatnych wywołań, indeks to atrapa w pamięci."""

from __future__ import annotations

import asyncio
import hashlib
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from ragger.auth.keys import ApiKeyService
from ragger.contracts.chunks import Chunk
from ragger.index.memory import MemoryChunkIndexer
from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app

PEPPER = "test-pepper-0123456789abcdef0123456789abcdef"
MINIMAL_PDF = b"%PDF-1.4\n% fake minimal\n"


def _bearer(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


@pytest.fixture()
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    with TestClient(create_app()) as client:
        state = client.app.state.ragger
        keys = ApiKeyService(state.settings.sqlite_path(), PEPPER)
        client.app.state.api_keys = keys
        index = MemoryChunkIndexer()
        state.indexer = index
        state.worker._indexer = index  # type: ignore[attr-defined]
        try:
            yield client, keys, state, index
        finally:
            keys.close()


def _seed(state, index, groups: list[str]) -> UUID:
    doc_id = uuid4()
    state.store.queue_document(
        doc_id=doc_id,
        job_id=uuid4(),
        batch_id=uuid4(),
        filename=f"{doc_id}.pdf",
        title="Regulamin",
        content_hash=hashlib.sha256(str(doc_id).encode()).hexdigest(),
        storage_key=f"{doc_id}.pdf",
        created_at=datetime.now(UTC),
        group_ids=groups,
    )
    text = "Opłata za kartę wynosi 12,50 zł."
    chunk = Chunk(
        chunk_id=uuid4(),
        doc_id=doc_id,
        title="Regulamin",
        page=1,
        page_end=None,
        section=None,
        path="Regulamin",
        kind="text",
        text=text,
        content_hash=hashlib.sha256(text.encode()).hexdigest(),
        owner_id="local",
        group_ids=tuple(groups),
    )
    asyncio.run(index.index_chunks([chunk]))
    return doc_id


def _key(keys: ApiKeyService, groups: list[str], scopes=("read", "write")):
    return keys.create_key(
        app_name="app",
        group_ids=groups,
        scopes=list(scopes),
        rate_limit_per_minute=100000,
    )


def _index_groups(index: MemoryChunkIndexer, doc_id: UUID) -> set[tuple[str, ...]]:
    return {c.group_ids for c in index.chunks.values() if c.doc_id == doc_id}


# --- 1. odpięcie od jednej grupy -------------------------------------------
def test_holder_detaches_one_group_in_registry_and_index(env) -> None:
    client, keys, state, index = env
    a, b = keys.create_group("a", slug="a"), keys.create_group("b", slug="b")
    doc = _seed(state, index, [a, b])
    key = _key(keys, [a, b])

    r = client.delete(f"/v1/documents/{doc}/groups/{a}", headers=_bearer(key.key))

    assert r.status_code == 200
    assert r.json() == {"doc_id": str(doc), "group_ids": [b]}
    assert state.store.document_groups(doc) == (b,)
    assert _index_groups(index, doc) == {(b,)}


def test_last_group_cannot_be_detached(env) -> None:
    client, keys, state, index = env
    a = keys.create_group("a", slug="a")
    doc = _seed(state, index, [a])
    key = _key(keys, [a])

    r = client.delete(f"/v1/documents/{doc}/groups/{a}", headers=_bearer(key.key))

    assert r.status_code == 409
    assert r.json()["error"] == "last_group"
    assert state.store.document_groups(doc) == (a,)
    assert _index_groups(index, doc) == {(a,)}


def test_caller_outside_the_group_cannot_detach_it(env) -> None:
    """Klucz widzi dokument przez grupę B, ale nie należy do A: nie może jej odpiąć."""
    client, keys, state, index = env
    a, b = keys.create_group("a", slug="a"), keys.create_group("b", slug="b")
    doc = _seed(state, index, [a, b])
    key = _key(keys, [b])

    r = client.delete(f"/v1/documents/{doc}/groups/{a}", headers=_bearer(key.key))

    assert r.status_code == 403
    assert state.store.document_groups(doc) == tuple(sorted((a, b)))


def test_stranger_does_not_learn_the_document_exists(env) -> None:
    client, keys, state, index = env
    a, b = keys.create_group("a", slug="a"), keys.create_group("b", slug="b")
    doc = _seed(state, index, [a, b])
    key = _key(keys, [keys.create_group("c", slug="c")])

    r = client.delete(f"/v1/documents/{doc}/groups/{a}", headers=_bearer(key.key))

    assert r.status_code == 404
    assert state.store.document_groups(doc) == tuple(sorted((a, b)))


def test_key_without_write_scope_cannot_detach(env) -> None:
    client, keys, state, index = env
    a, b = keys.create_group("a", slug="a"), keys.create_group("b", slug="b")
    doc = _seed(state, index, [a, b])
    key = _key(keys, [a, b], scopes=("read",))

    r = client.delete(f"/v1/documents/{doc}/groups/{a}", headers=_bearer(key.key))

    assert r.status_code == 403
    assert state.store.document_groups(doc) == tuple(sorted((a, b)))


def test_detaching_a_group_the_document_is_not_in_is_404(env) -> None:
    client, keys, state, index = env
    a, b = keys.create_group("a", slug="a"), keys.create_group("b", slug="b")
    doc = _seed(state, index, [a])
    key = _key(keys, [a, b])

    r = client.delete(f"/v1/documents/{doc}/groups/{b}", headers=_bearer(key.key))

    assert r.status_code == 404
    assert state.store.document_groups(doc) == (a,)


def test_index_failure_leaves_the_registry_unchanged(env) -> None:
    client, keys, state, index = env
    a, b = keys.create_group("a", slug="a"), keys.create_group("b", slug="b")
    doc = _seed(state, index, [a, b])
    key = _key(keys, [a, b])
    index.fail = True

    r = client.delete(f"/v1/documents/{doc}/groups/{a}", headers=_bearer(key.key))

    assert r.status_code == 503
    assert r.json()["error"] == "index_unavailable"
    assert state.store.document_groups(doc) == tuple(sorted((a, b)))
    index.fail = False
    retry = client.delete(f"/v1/documents/{doc}/groups/{a}", headers=_bearer(key.key))
    assert retry.status_code == 200


# --- 3. błąd indeksu przy usuwaniu -------------------------------------------
def test_trash_with_index_down_reports_error_and_keeps_document_live(env) -> None:
    client, keys, state, index = env
    a = keys.create_group("a", slug="a")
    doc = _seed(state, index, [a])
    h = _bearer(_key(keys, [a]).key)
    index.fail = True

    r = client.delete(f"/v1/documents/{doc}", headers=h)

    assert r.status_code == 503
    assert r.json()["error"] == "index_unavailable"
    assert state.store.document_deleted_at(doc, "local") is None  # nadal aktywny
    index.fail = False
    assert client.delete(f"/v1/documents/{doc}", headers=h).status_code == 200
    assert index.get_chunk(next(iter(index.chunks))) is None  # niewidoczny w indeksie


def test_purge_with_index_down_keeps_the_document_for_retry(env) -> None:
    client, keys, state, index = env
    a = keys.create_group("a", slug="a")
    doc = _seed(state, index, [a])
    h = _bearer(_key(keys, [a]).key)
    index.fail = True

    r = client.delete(f"/v1/documents/{doc}?purge=true", headers=h)

    assert r.status_code == 503
    assert state.store.document_owned_by(doc, "local")  # wiersz zostaje
    assert any(c.doc_id == doc for c in index.chunks.values())
    index.fail = False
    assert (
        client.delete(f"/v1/documents/{doc}?purge=true", headers=h).status_code == 204
    )
    assert not any(c.doc_id == doc for c in index.chunks.values())
    assert not state.store.document_owned_by(doc, "local")


def test_restore_with_index_down_keeps_document_in_trash(env) -> None:
    client, keys, state, index = env
    a = keys.create_group("a", slug="a")
    doc = _seed(state, index, [a])
    h = _bearer(_key(keys, [a]).key)
    assert client.delete(f"/v1/documents/{doc}", headers=h).status_code == 200
    index.fail = True

    r = client.post(f"/v1/documents/{doc}/restore", headers=h)

    assert r.status_code == 503
    assert state.store.document_in_trash(doc)  # nie „przywrócony, ale ukryty”


# --- 2. kosz w trakcie indeksowania ------------------------------------------
def _upload(client: TestClient, h: dict[str, str], group: str) -> tuple[UUID, UUID]:
    r = client.post(
        "/v1/documents",
        headers=h,
        data={"target": f"group:{group}"},
        files=[("files[]", ("doc.pdf", MINIMAL_PDF, "application/pdf"))],
    )
    assert r.status_code == 202, r.text
    item = r.json()["items"][0]
    return UUID(item["doc_id"]), UUID(item["job_id"])


def _wait_job(client, h, job_id, timeout=5.0) -> dict:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        body = client.get(f"/v1/jobs/{job_id}", headers=h).json()
        if body["status"] in ("completed", "failed"):
            return body
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def _stub_ingest(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
    return IngestPdfResult(markdown="# Stub\n\nBody.", pages={1: "Body."}, tables=())


def test_document_trashed_before_the_index_write_never_becomes_searchable(env) -> None:
    client, keys, state, index = env
    g = keys.create_group("g", slug="g")
    h = _bearer(_key(keys, [g]).key)
    seen: dict[str, UUID] = {}

    def trashing_ingest(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        # dokument ląduje w koszu w trakcie parsowania, przed zapisem do indeksu
        from ragger.db.store import utc_now

        state.store.soft_delete_document(seen["doc"], "local", deleted_at=utc_now())
        return _stub_ingest(pdf, ocr=ocr)

    state.worker._ingest = trashing_ingest  # type: ignore[method-assign]
    # rejestrujemy doc_id przed startem zadania: kolejka działa asynchronicznie,
    # więc ustawiamy je w tej samej pętli co upload
    orig = state.store.queue_document

    def capture(**kw):
        seen["doc"] = kw["doc_id"]
        return orig(**kw)

    state.store.queue_document = capture  # type: ignore[method-assign]
    doc, job = _upload(client, h, g)

    body = _wait_job(client, h, job)

    assert body["status"] == "failed"
    assert not any(c.doc_id == doc for c in index.chunks.values())


def test_document_trashed_during_the_index_write_is_cleaned_up(env) -> None:
    client, keys, state, index = env
    g = keys.create_group("g", slug="g")
    h = _bearer(_key(keys, [g]).key)
    state.worker._ingest = _stub_ingest  # type: ignore[method-assign]
    original = index.index_chunks

    async def trash_while_writing(chunks):
        await original(chunks)
        from ragger.db.store import utc_now

        # użytkownik kasuje dokument dokładnie po zapisie, przed końcem zadania
        state.store.soft_delete_document(
            chunks[0].doc_id, "local", deleted_at=utc_now()
        )

    index.index_chunks = trash_while_writing  # type: ignore[method-assign]
    doc, job = _upload(client, h, g)

    body = _wait_job(client, h, job)

    assert body["status"] == "failed"
    assert not any(c.doc_id == doc for c in index.chunks.values())
    assert state.store.document_in_trash(doc)
