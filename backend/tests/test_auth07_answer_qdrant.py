"""AUTH-07: `/v1/answer` na prawdziwym Qdrant — izolacja grup dwóch kluczy API.

Retrieval idzie przez prawdziwy Qdrant v1.16.3 (`QDRANT_TEST_URL`, marker
`integration`; bez URL test jest pomijany, w CI wymagany). Embeddingi/decyzje/LLM
to atrapy bez sieci; atrapa LLM zapisuje prompt, więc sprawdzamy, że cudzy tekst
nie trafia ani do SSE, ani do modelu.
"""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from openrouter_mock import openrouter_transport
from openrouter_stream_mock import openrouter_sse
from qdrant_client import AsyncQdrantClient
from test_api_keys import PEPPER
from test_bm25 import tokenizer
from test_qdrant import chunk
from test_search_api import frames

from ragger.answer_llm import OpenRouterAnswer
from ragger.auth.keys import ApiKeyService
from ragger.bm25 import PolishBM25
from ragger.config import Settings
from ragger.embeddings import OpenRouterEmbeddings
from ragger.indexing import TextChunkIndexer
from ragger.main import create_app
from ragger.prompt_loader import PromptLoader
from ragger.search import SearchPipeline

TEXT_A = "sekret-grupy-alfa kredyt hipoteczny"
TEXT_B = "sekret-grupy-beta kredyt hipoteczny"


def _chunk(owner: str, group: str, text: str):
    base = chunk(owner, (group,))
    digest = hashlib.sha256(text.encode()).hexdigest()
    return base.model_copy(update={"text": text, "content_hash": digest})


def _bearer(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


@pytest.mark.integration
def test_answer_real_qdrant_isolates_two_groups(
    server_url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    service = ApiKeyService(tmp_path / "auth.sqlite", PEPPER)
    group_a = service.create_group("Bank A", slug="bank-a")
    group_b = service.create_group("Bank B", slug="bank-b")
    service.create_application("App A", [group_a])
    service.create_application("App B", [group_b])
    key_a = service.create_key(app_name="App A", group_ids=[group_a], scopes=["read"])
    key_b = service.create_key(app_name="App B", group_ids=[group_b], scopes=["read"])

    chunk_a = _chunk("owner-a", group_a, TEXT_A)
    chunk_b = _chunk("owner-b", group_b, TEXT_B)
    shared = chunk("owner-shared", (group_a, group_b))
    collection = "test_" + uuid4().hex
    bm25 = PolishBM25(tmp_path / "terms", nlp=tokenizer())
    mock = openrouter_transport()
    llm_prompts: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/chat/completions"):
            llm_prompts.append(request.content.decode())
            return openrouter_sse(['{"text":"Odpowiedź [1]","abstain":false}'])
        return mock.handler(request)  # type: ignore[return-value]

    provider = httpx.AsyncClient(transport=httpx.MockTransport(handle))

    async def build(client: AsyncQdrantClient, *, populate: bool) -> TextChunkIndexer:
        index = TextChunkIndexer(client, OpenRouterEmbeddings(provider, "fake"), bm25)
        index.collection_name = collection
        if populate:
            await index.provision()
            await index.index_chunks([chunk_a, chunk_b, shared])
        return index

    setup_client = AsyncQdrantClient(url=server_url)
    asyncio.run(build(setup_client, populate=True))
    asyncio.run(setup_client.close())

    # Osobny klient dla aplikacji: wiąże się z pętlą zdarzeń TestClient, nie z setupem.
    app_client = AsyncQdrantClient(url=server_url)
    try:
        app = create_app()
        with TestClient(app) as client:
            index = TextChunkIndexer(
                app_client, OpenRouterEmbeddings(provider, "fake"), bm25
            )
            index.collection_name = collection
            index.ready = True  # kolekcja zaprowizjonowana w setupie
            from ragger.decisions import OpenRouterDecisions

            client.app.state.api_keys = service
            client.app.state.search = SearchPipeline(
                index,
                bm25,
                OpenRouterEmbeddings(provider, "fake"),
                OpenRouterDecisions(provider, "fake"),
            )
            client.app.state.answer_generator = OpenRouterAnswer(
                provider,
                "synthetic-key",
                prompt_loader=PromptLoader(Settings(), provider),
            )

            def ask(key: str, **extra: object) -> httpx.Response:
                return client.post(
                    "/v1/answer",
                    json={"query": "kredyt hipoteczny", "stream_tokens": False} | extra,
                    headers=_bearer(key),
                )

            for key, own, own_text, foreign_text, foreign_group in (
                (key_a.key, chunk_a, TEXT_A, TEXT_B, group_b),
                (key_b.key, chunk_b, TEXT_B, TEXT_A, group_a),
            ):
                llm_prompts.clear()
                response = ask(key)
                assert response.status_code == 200
                events = frames(response.text)
                assert [name for name, _ in events] == ["fragments", "answer", "done"]
                fragments = events[0][1]["results"]
                assert {f["chunk_id"] for f in fragments} == {
                    str(own.chunk_id),
                    str(shared.chunk_id),
                }
                answer = events[1][1]
                allowed_ids = {str(own.chunk_id), str(shared.chunk_id)}
                cited_ids = {s["chunk_id"] for s in answer["sources"]}
                assert cited_ids and cited_ids <= allowed_ids
                # Cudzy tekst nie wycieka ani do klienta, ani do modelu.
                assert foreign_text not in response.text
                assert len(llm_prompts) == 1
                assert own_text in llm_prompts[0]
                assert foreign_text not in llm_prompts[0]

                # The same ACL boundary applies to the non-generative search API.
                search = client.post(
                    "/v1/search",
                    json={"query": "kredyt hipoteczny", "top_k": 10},
                    headers=_bearer(key),
                )
                assert search.status_code == 200
                search_ids = {row["chunk_id"] for row in search.json()["results"]}
                assert search_ids == {str(own.chunk_id), str(shared.chunk_id)}
                assert foreign_text not in search.text

                # Abuse: cudza grupa w scope → 403 przed retrievalem, LLM nietknięty.
                llm_prompts.clear()
                denied = ask(key, scope={"group_ids": [foreign_group]})
                assert denied.status_code == 403
                assert denied.json()["error"] == "forbidden_group"
                assert foreign_text not in denied.text
                assert llm_prompts == []

                # Abuse: bezpośrednie wskazanie cudzego dokumentu → brak wyników.
                foreign_doc = (chunk_b if own is chunk_a else chunk_a).doc_id
                scoped = ask(key, scope={"doc_ids": [str(foreign_doc)]})
                assert scoped.status_code == 200
                scoped_events = frames(scoped.text)
                assert scoped_events[0][1]["results"] == []
                assert scoped_events[1][1]["abstain"] is True
                assert llm_prompts == []
    finally:

        async def cleanup() -> None:
            cleanup_client = AsyncQdrantClient(url=server_url)
            await cleanup_client.delete_collection(collection)
            await cleanup_client.close()
            await provider.aclose()

        asyncio.run(cleanup())
        service.close()
