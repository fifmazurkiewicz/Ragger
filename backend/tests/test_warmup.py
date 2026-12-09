import asyncio
from pathlib import Path

import httpx
import pytest

from ragger.bm25 import PolishBM25
from ragger.embeddings import OpenRouterEmbeddings
from ragger.warmup import shared_http_client, warmup_search_stack


def _tokenizer():
    import spacy
    from spacy.tokens import Doc

    vocab = spacy.blank("pl").vocab

    def nlp(text: str):
        words = text.split() or ["x"]
        return Doc(vocab, words=words, lemmas=[w.lower() for w in words])

    return nlp


def test_shared_http_client_is_async_client():
    client = shared_http_client()
    try:
        assert isinstance(client, httpx.AsyncClient)
    finally:
        asyncio.run(client.aclose())


def test_warmup_runs_bm25_qdrant_models_and_embed(tmp_path: Path):
    calls: list[str] = []

    class FakeQdrant:
        async def get_collection(self, name: str) -> object:
            calls.append(f"qdrant:{name}")
            return object()

    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method}:{request.url.path}")
        if request.url.path.endswith("/embeddings"):
            return httpx.Response(
                200,
                json={
                    "data": [{"index": 0, "embedding": [0.1] * 1024}],
                    "usage": {"prompt_tokens": 1, "total_tokens": 1},
                },
            )
        return httpx.Response(200, json={"data": []})

    async def run() -> None:
        bm25 = PolishBM25(tmp_path / "bm25.sqlite", nlp=_tokenizer())
        transport = httpx.MockTransport(handle)
        async with httpx.AsyncClient(transport=transport) as http:
            embeddings = OpenRouterEmbeddings(http, "fake-key", cache_size=8)
            await warmup_search_stack(
                bm25=bm25,
                qdrant=FakeQdrant(),  # type: ignore[arg-type]
                collection_name="chunks",
                http=http,
                api_key="fake-key",
                embeddings=embeddings,
            )
            # Warm embed should be cached for identical query.
            await embeddings.embed_query("warmup")

    asyncio.run(run())
    assert "qdrant:chunks" in calls
    assert any(c.startswith("GET:") and c.endswith("/models") for c in calls)
    assert sum(1 for c in calls if c.endswith("/embeddings")) == 1


def test_warmup_skips_paid_paths_without_api_key(tmp_path: Path):
    calls: list[str] = []

    class FakeQdrant:
        async def get_collection(self, name: str) -> object:
            calls.append("qdrant")
            return object()

    async def run() -> None:
        bm25 = PolishBM25(tmp_path / "bm25.sqlite", nlp=_tokenizer())

        def boom(_request: httpx.Request) -> httpx.Response:
            calls.append("http")
            return httpx.Response(500)

        async with httpx.AsyncClient(transport=httpx.MockTransport(boom)) as http:
            await warmup_search_stack(
                bm25=bm25,
                qdrant=FakeQdrant(),  # type: ignore[arg-type]
                collection_name="chunks",
                http=http,
                api_key="",
                embeddings=OpenRouterEmbeddings(http, ""),
            )

    asyncio.run(run())
    assert calls == ["qdrant"]


def test_polish_model_loads_eagerly_when_nlp_omitted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    calls: list[int] = []

    def fake_load():
        calls.append(1)
        return _tokenizer()

    monkeypatch.setattr("ragger.bm25.load_polish_model", fake_load)
    PolishBM25(tmp_path / "bm25.sqlite")
    assert calls == [1]
