"""D-61 / D-148 / D-150: admin widzi w `/v1/search` i `/v1/answer` to samo co inni.

Sesja z `admin_session_secret` i konto `role=admin` nie mają ograniczenia grup,
ale kosz i niepublikowana warstwa analizy są dla nich niewidoczne, a
`scope.metadata` zawęża wynik. Prawdziwy Qdrant (`QDRANT_TEST_URL`), LLM i
embeddingi to atrapy bez sieci.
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
from ragger.db.users import UserStore
from ragger.decisions import OpenRouterDecisions
from ragger.embeddings import OpenRouterEmbeddings
from ragger.indexing import TextChunkIndexer
from ragger.main import create_app
from ragger.prompt_loader import PromptLoader
from ragger.search import SearchPipeline

SECRET = "dev-admin-secret"  # gitleaks:allow (syntetyczna wartość testowa)
LIVE = "tekst-opublikowany kredyt hipoteczny"
TAGGED = "tekst-otagowany kredyt hipoteczny"
TRASHED = "tekst-z-kosza kredyt hipoteczny"
DRAFT = "tekst-niepublikowany kredyt hipoteczny"


def _chunk(group: str, text: str):
    digest = hashlib.sha256(text.encode()).hexdigest()
    return chunk("owner", (group,)).model_copy(
        update={"text": text, "content_hash": digest}
    )


@pytest.mark.integration
@pytest.mark.parametrize("who", ["admin_secret", "admin_account"])
def test_admin_never_reads_trash_or_hidden_layer(
    server_url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, who: str
) -> None:
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    service = ApiKeyService(tmp_path / "auth.sqlite", PEPPER)
    group = service.create_group("Bank A", slug="bank-a")
    store = UserStore(tmp_path / "auth.sqlite")
    admin = store.create_user("root", "correct horse battery", "admin")
    token = SECRET if who == "admin_secret" else store.create_session(admin.id)

    live, tagged, trashed, draft = (
        _chunk(group, text) for text in (LIVE, TAGGED, TRASHED, DRAFT)
    )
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

    def indexer(client: AsyncQdrantClient) -> TextChunkIndexer:
        index = TextChunkIndexer(client, OpenRouterEmbeddings(provider, "fake"), bm25)
        index.collection_name = collection
        return index

    async def populate() -> None:
        client = AsyncQdrantClient(url=server_url)
        index = indexer(client)
        await index.provision()
        await index.index_chunks([live, tagged, trashed])
        await index.index_analysis_chunks([draft], analysis_id="session-1")
        await index.set_document_metadata(tagged.doc_id, {"product": "alfa"})
        await index.set_document_searchable(trashed.doc_id, searchable=False)
        await client.close()

    asyncio.run(populate())
    app_client = AsyncQdrantClient(url=server_url)
    try:
        with TestClient(create_app()) as client:
            index = indexer(app_client)
            index.ready = True
            client.app.state.api_keys = service
            client.app.state.user_store = store
            client.app.state.admin_session_secret = SECRET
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
            headers = {"Cookie": f"ragger_session={token}"}

            def found(**extra: object) -> set[str]:
                response = client.post(
                    "/v1/search",
                    json={"query": "kredyt hipoteczny", "top_k": 10} | extra,
                    headers=headers,
                )
                assert response.status_code == 200, response.text
                return {row["chunk_id"] for row in response.json()["results"]}

            def answered(**extra: object) -> set[str]:
                llm_prompts.clear()
                response = client.post(
                    "/v1/answer",
                    json={"query": "kredyt hipoteczny", "stream_tokens": False} | extra,
                    headers=headers,
                )
                assert response.status_code == 200, response.text
                assert llm_prompts, "answer must reach the model"
                for hidden in (TRASHED, DRAFT):
                    assert hidden not in response.text
                    assert hidden not in llm_prompts[-1]
                return {r["chunk_id"] for r in frames(response.text)[0][1]["results"]}

            visible = {str(live.chunk_id), str(tagged.chunk_id)}
            assert found() == visible
            assert answered() == visible

            # Wskazanie dokumentu wprost nie otwiera kosza ani szkicu.
            hidden_docs = [str(trashed.doc_id), str(draft.doc_id)]
            assert found(scope={"doc_ids": hidden_docs}) == set()

            only_alfa = {"metadata": {"product": "alfa"}}
            assert found(scope=only_alfa) == {str(tagged.chunk_id)}
            assert answered(scope=only_alfa) == {str(tagged.chunk_id)}
    finally:

        async def cleanup() -> None:
            cleanup_client = AsyncQdrantClient(url=server_url)
            await cleanup_client.delete_collection(collection)
            await cleanup_client.close()
            await provider.aclose()

        asyncio.run(cleanup())
        store.close()
        service.close()
