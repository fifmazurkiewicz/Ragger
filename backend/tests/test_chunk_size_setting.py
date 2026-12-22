"""RG-experiments-runner B-1/B-2: chunk size and collection are settings."""

from __future__ import annotations

from uuid import UUID

import pytest
from pydantic import ValidationError

from ragger.config import Settings
from ragger.ingest.chunking import MAX_TEXT_CHARS, structural_chunks
from ragger.ingest.docling import IngestPdfResult

DOC = UUID("6f3b2c5a-7d3e-4a1b-9c8d-2e1f0a9b8c7d")
PARAGRAPHS = "\n\n".join(f"Akapit {i}. " + "słowo " * 40 for i in range(30))
MD = "# Taryfa\n\n" + PARAGRAPHS


def _chunks(**kw):
    return structural_chunks(
        DOC, IngestPdfResult(markdown=MD, pages={1: MD}, tables=()), title="T", **kw
    )


def test_default_chunking_is_unchanged():
    assert MAX_TEXT_CHARS == 1500
    assert [c.chunk_id for c in _chunks()] == [
        c.chunk_id for c in _chunks(max_text_chars=MAX_TEXT_CHARS)
    ]


def test_smaller_limit_gives_more_and_smaller_chunks_with_same_text():
    big, small = _chunks(max_text_chars=2200), _chunks(max_text_chars=600)
    assert len(small) > len(big)
    assert max(len(c.text) for c in small) <= 600
    assert max(len(c.text) for c in big) <= 2200
    squash = lambda cs: "".join("".join(c.text.split()) for c in cs)  # noqa: E731
    assert squash(small) == squash(big)  # no text lost or duplicated


def test_settings_validate_chunk_size_and_collection(monkeypatch):
    assert (
        Settings().chunk_max_text_chars == 1500 and Settings().qdrant_collection is None
    )
    monkeypatch.setenv("CHUNK_MAX_TEXT_CHARS", "1000")
    monkeypatch.setenv("QDRANT_COLLECTION", "ragger_exp_run1_c1000")
    s = Settings()
    assert (s.chunk_max_text_chars, s.qdrant_collection) == (
        1000,
        "ragger_exp_run1_c1000",
    )
    for name, value in (
        ("CHUNK_MAX_TEXT_CHARS", "50"),
        ("CHUNK_MAX_TEXT_CHARS", "999999"),
        ("QDRANT_COLLECTION", "bad name/../x"),
    ):
        monkeypatch.setenv(name, value)
        with pytest.raises(ValidationError):
            Settings()
        monkeypatch.undo()


def test_rerank_keeps_top_n_results_and_defaults_to_five():
    """B-6: the lab can study top_k > 5; the published default stays 5."""
    import asyncio

    import httpx
    from test_decisions import candidate

    from ragger.rerank import OpenRouterRerank, rerank_candidates

    sent: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        body = json.loads(request.content)
        sent.append(body["top_n"])
        rows = [
            {"index": i, "relevance_score": 1 - i / 100} for i in range(body["top_n"])
        ]
        return httpx.Response(200, json={"results": rows})

    cands = [candidate(str(i)) for i in range(12)]

    async def run(top_n: int | None):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            r = (
                OpenRouterRerank(http, "k")
                if top_n is None
                else OpenRouterRerank(http, "k", top_n)
            )
            return await rerank_candidates(r, "q", cands)  # type: ignore[arg-type]

    assert len(asyncio.run(run(None)).ranked) == 5
    assert len(asyncio.run(run(10)).ranked) == 10 and sent == [5, 10]
    assert Settings().rerank_top_n == 5
