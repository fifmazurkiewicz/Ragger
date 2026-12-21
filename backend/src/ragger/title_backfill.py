"""Re-derive titles of documents still titled by their raw file-name slug."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol
from uuid import UUID, uuid5

from ragger.contracts.chunks import Chunk
from ragger.db.store import IngestStore
from ragger.document_title import document_title, humanize_filename, is_filename_title
from ragger.ingest.chunking import _CHUNK_NS

Change = tuple[UUID, str, str]  # doc_id, old title, new title
MAX_TITLE = 90
_MIN_LETTERS = 4
_PAGE_NOISE = re.compile(
    r"^(?:(?:strona|str\.?|page|s\.)\s*)?\d+(?:\s*(?:/|z|of)\s*\d+)?$", re.IGNORECASE
)
_MARKUP = re.compile(r"[#*_`|>\\]+")


class ChunkSource(Protocol):
    async def list_chunks_for_document(self, doc_id: UUID) -> list[Chunk]: ...


def first_chunk(chunks: Sequence[Chunk]) -> Chunk | None:
    """The chunk with the lowest ordinal (recovered from its deterministic id)."""
    best: tuple[int, Chunk] | None = None
    for chunk in chunks:
        for ordinal in range(len(chunks) * 4 + 16):
            key = f"{chunk.doc_id}:{ordinal}:{chunk.content_hash}"
            if uuid5(_CHUNK_NS, key) == chunk.chunk_id:
                if best is None or ordinal < best[0]:
                    best = (ordinal, chunk)
                break
    return None if best is None else best[1]


def clean_title(raw: str) -> str | None:
    """One display line: no markup or page numbers, capitalized, at most ~90 chars."""
    text = " ".join(_MARKUP.sub(" ", raw).split()).strip(" .:;,-—–")
    if (
        not text
        or _PAGE_NOISE.match(text)
        or sum(c.isalpha() for c in text) < _MIN_LETTERS
        or "/" in text
    ):
        return None
    if len(text) > MAX_TITLE:
        text = text[:MAX_TITLE].rsplit(" ", 1)[0].rstrip(" .:;,-—–") + "…"
    if text.isupper():  # SHOUTING headings -> ordinary case, diacritics kept
        text = text.lower()
    return text[:1].upper() + text[1:]


def content_title(chunks: Sequence[Chunk]) -> str | None:
    """Title from indexed content: first heading, else the first lines of chunk 1."""
    first = first_chunk(chunks)
    if first is None:
        return None
    if first.section:
        heading = clean_title(first.section.split(" › ")[0])
        if heading:
            return heading
    for line in first.text.splitlines()[:6]:
        title = clean_title(line)
        if title:
            return title
    return None


async def plan_title_backfill(
    store: IngestStore, data_dir: Path, index: ChunkSource
) -> list[Change]:
    """Titles to change. Only slug titles qualify, so a second run finds nothing.

    Source order: indexed content (Polish diacritics intact), PDF/DOCX metadata of
    the stored file, humanized file name.
    """
    base = data_dir.resolve()
    changes: list[Change] = []
    for doc_id, filename, title, storage_key in store.documents_for_title_backfill():
        if not (
            is_filename_title(title, filename) or title == humanize_filename(filename)
        ):
            continue
        new = content_title(await index.list_chunks_for_document(doc_id))
        if new is None:
            new = humanize_filename(filename)
            path = (base / storage_key).resolve()
            if path.is_relative_to(base) and path.is_file():
                new = document_title(filename, path.read_bytes())
        if new != title:
            changes.append((doc_id, title, new))
    return changes
