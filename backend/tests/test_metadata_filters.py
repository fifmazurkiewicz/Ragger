"""RG-METADATA-FILTERS: klient pyta o konkretny produkt bez znajomości nazw plików.

Oczekiwania z karty: metadane nadaje właściciel korpusu (ingest/CLI), /v1/search
przyjmuje dozwolone filtry, a ACL zostaje nadrzędny (filtr tylko zawęża)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from qdrant_client import AsyncQdrantClient
from qdrant_client import models as m
from test_api_keys import PEPPER
from test_document_catalog import MINIMAL_PDF

from ragger.auth.keys import ApiKeyService
from ragger.db.store import IngestStore
from ragger.doc_metadata import MetadataError, parse_metadata_json, validate_metadata
from ragger.ingest.docling import IngestPdfResult
from ragger.main import create_app
from ragger.qdrant import Principal, Scope, acl_filter
from ragger.search import Retrieval

# --- walidacja: zamknięta lista kluczy, wartości-slugi ---


def test_valid_metadata_is_accepted_and_normalized():
    assert validate_metadata(
        {"doc_type": "tabela-oplat", "product": "pko_konto_za_zero"}
    ) == {
        "product": "pko_konto_za_zero",
        "doc_type": "tabela-oplat",
    }


@pytest.mark.parametrize(
    "raw",
    [
        {"filename": "x.pdf"},  # klucz spoza listy
        {"product": "Konto Za Zero"},  # spacje i wielkie litery
        {"product": "../etc"},
        {"product": "a" * 65},
        {"product": ""},
        {"product": 5},
        {"product": {"$ne": "x"}},  # próba przemycenia wyrażenia filtra
        ["product"],
    ],
)
def test_invalid_metadata_is_rejected(raw):
    with pytest.raises(MetadataError):
        validate_metadata(raw)


def test_metadata_json_must_be_valid_json():
    with pytest.raises(MetadataError):
        parse_metadata_json("{product: x")


# --- ACL nadrzędny: filtr tylko zawęża ---


def test_metadata_condition_is_added_next_to_the_acl_never_instead_of_it():
    principal = Principal(owner_id=None, group_ids=("bank-a",), kind="api_key", id="k1")

    flt = acl_filter(principal, Scope(metadata={"product": "konto-a"}))

    keys = [getattr(c, "key", None) for c in flt.must]
    assert "metadata.product" in keys
    acl = next(c for c in flt.must if isinstance(c, m.Filter))  # blok (owner OR grupy)
    assert acl.should and acl.should[0].key == "group_ids"


def test_no_grants_still_denies_even_with_metadata_filter():
    with pytest.raises(PermissionError):
        acl_filter(
            Principal(owner_id=None, group_ids=(), kind="api_key"),
            Scope(metadata={"product": "x"}),
        )


def _points():
    def point(doc_group: str, product: str) -> m.PointStruct:
        return m.PointStruct(
            id=str(uuid4()),
            vector=[0.1, 0.2],
            payload={
                "owner_id": "local",
                "group_ids": [doc_group],
                "doc_id": str(uuid4()),
                "metadata": {"product": product},
            },
        )

    return [
        point("bank-a", "konto-a"),
        point("bank-a", "konto-b"),
        point("bank-b", "konto-a"),  # ten sam produkt, cudza grupa
    ]


def test_filter_narrows_within_acl_and_cannot_reach_foreign_group():
    async def run():
        client = AsyncQdrantClient(":memory:")
        await client.create_collection(
            "t", vectors_config=m.VectorParams(size=2, distance=m.Distance.COSINE)
        )
        await client.upsert("t", _points(), wait=True)
        principal = Principal(
            owner_id=None, group_ids=("bank-a",), kind="api_key", id="k"
        )

        async def visible(scope):
            flt = acl_filter(principal, scope)
            found, _ = await client.scroll("t", scroll_filter=flt, limit=10)
            return sorted(
                (p.payload["group_ids"][0], p.payload["metadata"]["product"])
                for p in found
            )

        return (
            await visible(None),
            await visible(Scope(metadata={"product": "konto-a"})),
            await visible(Scope(metadata={"product": "nie-ma"})),
        )

    everything, narrowed, none = asyncio.run(run())

    assert everything == [("bank-a", "konto-a"), ("bank-a", "konto-b")]
    assert narrowed == [("bank-a", "konto-a")]  # bank-b/konto-a nigdy nie wchodzi
    assert none == []


# --- /v1/search ---


class Recorder:
    def __init__(self):
        self.scopes: list[Scope | None] = []

    async def retrieve(self, query, principal, scope=None, **kwargs):
        self.scopes.append(scope)
        return Retrieval([], [], [])


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    service = ApiKeyService(tmp_path / "auth.sqlite", PEPPER)
    group = service.create_group("Bank A", slug="bank-a")
    service.create_application("App A", [group])
    key = service.create_key(app_name="App A", group_ids=[group], scopes=["read"])
    recorder = Recorder()
    with TestClient(create_app()) as client:
        client.app.state.api_keys = service
        client.app.state.search = recorder
        yield client, recorder, key
    service.close()


def _search(client, key, scope, path="/v1/search"):
    return client.post(
        path,
        headers={"Authorization": f"Bearer {key.key}"},
        json={"query": "Ile kosztuje przelew?", "scope": scope},
    )


@pytest.mark.parametrize("path", ["/v1/search", "/v1/answer"])
def test_metadata_filter_reaches_retrieval(api, path):
    client, recorder, key = api

    response = _search(
        client, key, {"metadata": {"product": "pko_konto_za_zero"}}, path
    )

    assert response.status_code == 200
    assert recorder.scopes[-1] is not None
    assert dict(recorder.scopes[-1].metadata) == {"product": "pko_konto_za_zero"}


@pytest.mark.parametrize(
    "metadata",
    [
        {"filename": "x"},
        {"product": "Źle Zapisane"},
        {"product": "x", "doc_type": "y", "a": "b"},
    ],
)
def test_unknown_key_or_bad_value_is_invalid_scope_and_reaches_no_retrieval(
    api, metadata
):
    client, recorder, key = api

    response = _search(client, key, {"metadata": metadata})

    assert response.status_code in (400, 422)
    assert recorder.scopes == []


def test_metadata_does_not_launder_a_foreign_group(api):
    client, recorder, key = api

    response = _search(
        client, key, {"group_ids": ["bank-b"], "metadata": {"product": "konto-a"}}
    )

    assert response.status_code == 403
    assert recorder.scopes == []


# --- ingest i magazyn ---


@pytest.fixture()
def ingest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    from ragger.index.memory import MemoryChunkIndexer

    def stub(pdf: Path, *, ocr: bool = False) -> IngestPdfResult:
        return IngestPdfResult(
            markdown="# Stub\n\nBody.", pages={1: "Body."}, tables=()
        )

    with TestClient(create_app()) as client:
        from conftest import open_ingest_without_bearer

        open_ingest_without_bearer(client)
        state = client.app.state.ragger
        index = MemoryChunkIndexer()
        state.indexer = index
        state.worker._indexer = index  # type: ignore[attr-defined]
        state.worker._ingest = stub  # type: ignore[method-assign]
        yield client, state


def test_upload_stores_owner_metadata_for_the_new_document(ingest):
    client, state = ingest

    response = client.post(
        "/v1/documents",
        files=[("files[]", ("tabela.pdf", MINIMAL_PDF, "application/pdf"))],
        data={"metadata": '{"product": "pko_konto_za_zero", "doc_type": "tabela"}'},
    )

    assert response.status_code == 202
    from uuid import UUID

    doc_id = UUID(response.json()["items"][0]["doc_id"])
    assert state.store.document_metadata(doc_id) == {
        "product": "pko_konto_za_zero",
        "doc_type": "tabela",
    }


@pytest.mark.parametrize("bad", ['{"filename": "x"}', "not json", '{"product": "A B"}'])
def test_upload_with_invalid_metadata_is_rejected_and_stores_nothing(ingest, bad):
    client, state = ingest

    response = client.post(
        "/v1/documents",
        files=[("files[]", ("a.pdf", MINIMAL_PDF, "application/pdf"))],
        data={"metadata": bad},
    )

    assert response.status_code == 422
    assert client.get("/v1/documents").json()["items"] == []


def test_upload_without_metadata_keeps_documents_unfiltered(ingest):
    client, state = ingest

    response = client.post(
        "/v1/documents",
        files=[("files[]", ("b.pdf", MINIMAL_PDF, "application/pdf"))],
    )

    from uuid import UUID

    assert (
        state.store.document_metadata(UUID(response.json()["items"][0]["doc_id"])) == {}
    )


def test_existing_database_gets_the_metadata_column(tmp_path):
    store = IngestStore(tmp_path / "old.sqlite")
    store.init_schema()
    columns = [r[1] for r in store._conn.execute("PRAGMA table_info(documents)")]  # noqa: SLF001
    assert "metadata" in columns
