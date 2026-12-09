"""Startup warm-up for search stack (spaCy/BM25, Qdrant, OpenRouter, query embed)."""

from __future__ import annotations

import asyncio
import logging

import httpx
from qdrant_client import AsyncQdrantClient

from ragger.bm25 import PolishBM25
from ragger.embeddings import OpenRouterEmbeddings

_LOG = logging.getLogger(__name__)
_OPENROUTER_MODELS = "https://openrouter.ai/api/v1/models"
_WARMUP_QUERY = "warmup"


async def warmup_search_stack(
    *,
    bm25: PolishBM25,
    qdrant: AsyncQdrantClient,
    collection_name: str,
    http: httpx.AsyncClient,
    api_key: str,
    embeddings: OpenRouterEmbeddings | None,
) -> None:
    """Best-effort warm-up; failures are logged and never block startup."""
    try:
        await asyncio.to_thread(bm25.query, _WARMUP_QUERY)
    except Exception:
        _LOG.warning("warmup_bm25_skipped")

    try:
        await qdrant.get_collection(collection_name)
    except Exception:
        _LOG.warning("warmup_qdrant_skipped")

    if not api_key.strip():
        return

    try:
        await http.get(
            _OPENROUTER_MODELS,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=5.0,
        )
    except Exception:
        _LOG.warning("warmup_openrouter_skipped")

    if embeddings is None:
        return
    try:
        await embeddings.embed_query(_WARMUP_QUERY)
    except Exception:
        _LOG.warning("warmup_embedding_skipped")


def shared_http_client() -> httpx.AsyncClient:
    """One process-wide client with keepalive for OpenRouter / Langfuse."""
    return httpx.AsyncClient(
        limits=httpx.Limits(max_keepalive_connections=20, max_connections=40),
        timeout=httpx.Timeout(30.0, connect=5.0),
    )
