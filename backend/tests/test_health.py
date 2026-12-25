import pytest
from fastapi.testclient import TestClient

from ragger.main import app


def test_health_reports_liveness_without_exposing_secrets(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic-provider-key")
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("QDRANT_URL", "http://127.0.0.1:1")
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "synthetic-provider-key" not in response.text


def test_startup_without_qdrant_preserves_liveness_and_denies_index(
    monkeypatch, tmp_path
):
    import asyncio

    from ragger.contracts.index import IndexingError
    from ragger.qdrant import Principal

    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("QDRANT_URL", "http://127.0.0.1:1")
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert not app.state.index_ready
        assert app.state.search is None
        with pytest.raises(IndexingError):
            asyncio.run(
                app.state.index.query(
                    principal=Principal(owner_id="local", group_ids=()),
                    vector=[1.0] * 1024,
                    using="dense",
                )
            )


@pytest.mark.integration
def test_startup_provisions_and_reuses_contract_collection(monkeypatch, tmp_path):
    import os

    server_url = os.environ.get("QDRANT_TEST_URL")
    if not server_url:
        if os.environ.get("CI"):
            pytest.fail("CI requires QDRANT_TEST_URL")
        pytest.skip("requires real Qdrant")
    from uuid import uuid4

    from qdrant_client import QdrantClient

    from ragger.indexing import TextChunkIndexer

    name = "test_startup_" + uuid4().hex

    class IsolatedIndexer(TextChunkIndexer):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.collection_name = name

    monkeypatch.setattr("ragger.main.TextChunkIndexer", IsolatedIndexer)
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("QDRANT_URL", server_url)
    for _ in range(2):
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
            assert app.state.index_ready
            assert app.state.index.ready
            assert isinstance(app.state.index, TextChunkIndexer)
            assert app.state.ragger.indexer is app.state.index
    qdrant = QdrantClient(url=server_url)
    try:
        info = qdrant.get_collection(name)
        assert set(info.payload_schema) == {
            "doc_id",
            "owner_id",
            "group_ids",
            "content_hash",
            "page",
            "searchable",
            "layer_hidden",
            "analysis_id",
        }

    finally:
        qdrant.delete_collection(name)
        qdrant.close()
