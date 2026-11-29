import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from fastapi import FastAPI
from pydantic import BaseModel
from qdrant_client import AsyncQdrantClient

from ragger.bm25 import PolishBM25
from ragger.config import Settings
from ragger.embeddings import OpenRouterEmbeddings
from ragger.indexing import TextChunkIndexer
from ragger.qdrant import QdrantIndex
from ragger.search import SearchPipeline
from ragger.search_api import router as search_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    http = httpx.AsyncClient()
    embeddings = OpenRouterEmbeddings(
        http, settings.openrouter_api_key.get_secret_value()
    )
    app.state.embeddings = embeddings
    client = AsyncQdrantClient(
        url=str(settings.qdrant_url), timeout=2, check_compatibility=False
    )
    index = QdrantIndex(client)
    app.state.index = index
    app.state.index_ready = False
    app.state.search = None
    try:
        try:
            index = TextChunkIndexer(
                client, embeddings, PolishBM25(settings.bm25_dictionary_path)
            )
            app.state.index = index
            app.state.bm25 = index.bm25
            app.state.search = SearchPipeline(index, index.bm25, embeddings)
            await index.provision()
            app.state.index_ready = True
        except Exception:
            # Technical code only: SDK exceptions may contain private URLs/payloads.
            logging.getLogger(__name__).warning("index_unavailable")
        yield
    finally:
        await client.close()
        await http.aclose()


app = FastAPI(title="Ragger", lifespan=lifespan)
app.include_router(search_router)


class Health(BaseModel):
    status: Literal["ok"] = "ok"


@app.get("/health", tags=["health"])
def health() -> Health:
    """Process liveness only; external providers are not checked."""
    return Health()
