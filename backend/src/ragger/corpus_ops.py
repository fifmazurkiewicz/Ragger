"""RG-corpus-ops: operator commands on the stored corpus (`ragger-admin corpus`).

- purge: permanent removal of documents (SQLite, Qdrant chunks, stored file).
- refetch-manifest: download manifest entries whose sha256 has no document and index
  them as a new version of the existing document with the same file name.

None of these start the ingest worker: the CLI is a separate process and must never
mark the running server's jobs as interrupted (so no `build_state`).
"""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID, uuid4

import httpx
import yaml  # type: ignore[import-untyped]
from qdrant_client import AsyncQdrantClient

from ragger.app_state import AppState
from ragger.config import Settings
from ragger.contracts.chunks import Chunk
from ragger.contracts.index import IndexingError
from ragger.db.store import IngestStore, utc_now
from ragger.ingest import ingest_docx, ingest_pdf, structural_chunks
from ragger.ingest.docling import IngestPdfResult
from ragger.ingest.hub import JobEventHub
from ragger.ingest.trash import purge_document
from ragger.manifest import ManifestEntry, load_manifest
from ragger.qdrant import COLLECTION, QdrantIndex
from ragger.storage import (
    document_suffix,
    sha256_bytes,
    validate_upload,
    write_pdf,
)

if TYPE_CHECKING:
    from ragger.indexing import TextChunkIndexer

MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024


def eprint(*args: object) -> None:
    print(*args, file=sys.stderr)


def load_products(path: Path | None) -> dict[str, str] | None:
    """`slug: Polish product name` overrides for the generic-title prefix."""
    if path is None:
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("products file must map product slug to name")
    return {str(k): str(v) for k, v in data.items()}


def make_qdrant(settings: Settings) -> tuple[AsyncQdrantClient, QdrantIndex]:
    client = AsyncQdrantClient(url=str(settings.qdrant_url), check_compatibility=False)
    index = QdrantIndex(client)
    index.collection_name = (
        settings.qdrant_collection_alias or settings.qdrant_collection or COLLECTION
    )
    index.ready = True  # payload-only; never provisions the collection
    return client, index


def make_text_indexer(
    settings: Settings, client: AsyncQdrantClient
) -> tuple[TextChunkIndexer, Callable[[], Awaitable[None]]]:
    """Indexer that embeds (paid OpenRouter call) and encodes BM25 terms."""
    from ragger.bm25 import PolishBM25
    from ragger.embeddings import OpenRouterEmbeddings
    from ragger.indexing import TextChunkIndexer

    key = settings.openrouter_api_key.get_secret_value()
    if not key:
        raise RuntimeError("OPENROUTER_API_KEY is not set")
    http = httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=5.0))
    indexer = TextChunkIndexer(
        client,
        OpenRouterEmbeddings(http, key),
        PolishBM25(settings.resolved_bm25_dictionary_path()),
    )
    indexer.collection_name = (
        settings.qdrant_collection_alias or settings.qdrant_collection or COLLECTION
    )
    return indexer, http.aclose


async def parse_document(path: Path) -> IngestPdfResult:
    fn = ingest_docx if path.suffix.lower() == ".docx" else ingest_pdf
    return await asyncio.to_thread(fn, path, ocr=False)


async def build_chunks(
    settings: Settings, store: IngestStore, doc_id: UUID, path: Path
) -> tuple[Chunk, ...]:
    ingested = await parse_document(path)
    title = store.document_title(doc_id) or path.suffix[1:].upper()
    return structural_chunks(
        doc_id,
        ingested,
        title=title,
        group_ids=tuple(store.document_groups(doc_id)),
        max_text_chars=settings.chunk_max_text_chars,
    )


# --- purge --------------------------------------------------------------------------


async def purge(settings: Settings, doc_ids: list[UUID], dry_run: bool) -> int:
    store = IngestStore(settings.sqlite_path())
    store.init_schema()
    known = set(store.document_ids())
    unknown = [d for d in doc_ids if d not in known]
    if unknown:
        eprint(f"unknown document id: {unknown[0]} (nothing purged)")
        return 2
    if dry_run:
        for doc_id in doc_ids:
            title = store.document_title(doc_id)
            print(f"would purge {doc_id}\t{store.document_filename(doc_id)}\t{title}")
        eprint(f"{len(doc_ids)} document(s) would be purged (dry run)")
        return 0
    client, index = make_qdrant(settings)
    # purge_document only needs store, indexer and settings; no worker is started.
    state = AppState(
        settings=settings,
        store=store,
        indexer=index,
        hub=JobEventHub(),
        worker=cast(Any, None),
    )
    done = 0
    try:
        for doc_id in dict.fromkeys(doc_ids):
            # Strict index delete first: on failure the document row is kept (retry).
            await index.delete_document_chunks(doc_id)
            await purge_document(state, doc_id)
            done += 1
            print(f"purged {doc_id}")
        return 0
    except IndexingError:
        eprint("index unavailable; remaining documents were not purged")
        return 1
    finally:
        eprint(f"{done} of {len(set(doc_ids))} document(s) purged")
        await client.close()


# --- refetch-manifest ---------------------------------------------------------------


async def _download(http: httpx.AsyncClient, url: str) -> bytes:
    body = bytearray()
    async with http.stream("GET", url) as response:
        response.raise_for_status()
        async for part in response.aiter_bytes():
            body.extend(part)
            if len(body) > MAX_DOWNLOAD_BYTES:
                raise ValueError("file too large")
    return bytes(body)


def _write_manifest(manifest: Path, entry_file: str, sha: str, size: int) -> None:
    raw = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    for item in raw["documents"]:
        if isinstance(item, dict) and item.get("file") == entry_file:
            item["sha256"] = sha
            item["bytes"] = size
    backup = manifest.with_name(manifest.name + ".bak")
    if not backup.exists():
        shutil.copy2(manifest, backup)
    tmp = manifest.with_name(manifest.name + ".tmp")
    tmp.write_text(
        yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    os.replace(tmp, manifest)


def _write_file(manifest: Path, entry_file: str, body: bytes) -> None:
    dest = (manifest.parent / entry_file).resolve()
    if not dest.is_relative_to(manifest.parent.resolve()):
        raise ValueError("manifest file path escapes its directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    tmp.write_bytes(body)
    os.replace(tmp, dest)


async def _index_new_version(
    settings: Settings,
    store: IngestStore,
    indexer: Any,
    doc_id: UUID,
    entry: ManifestEntry,
    filename: str,
    body: bytes,
    sha: str,
) -> int:
    """Versioning path of POST /v1/documents for an existing document, in-process."""
    job_id = uuid4()
    suffix = document_suffix(filename)
    path = write_pdf(settings, doc_id, body, suffix)
    store.queue_document_version(
        doc_id=doc_id,
        job_id=job_id,
        batch_id=uuid4(),
        filename=filename,
        title=entry.title,
        content_hash=sha,
        created_at=utc_now(),
    )
    store.merge_document_metadata(doc_id, entry.metadata())
    store.update_job(job_id, status="indexing", error_code=None)
    try:
        chunks = await build_chunks(settings, store, doc_id, path)
        await indexer.delete_document_chunks(doc_id)
        await indexer.index_chunks(chunks)
        await indexer.set_document_metadata(doc_id, store.document_metadata(doc_id))
    except IndexingError as exc:
        store.update_job(job_id, status="failed", error_code=exc.code)
        raise
    except Exception:
        store.update_job(job_id, status="failed", error_code="parse_failed")
        raise
    store.update_job(job_id, status="completed", chunks_count=len(chunks))
    return len(chunks)


async def refetch_manifest(
    settings: Settings,
    manifest: Path,
    files: list[str],
    dry_run: bool,
    products: dict[str, str] | None = None,
) -> int:
    entries = load_manifest(manifest, products=products)
    store = IngestStore(settings.sqlite_path())
    store.init_schema()
    have = set(store.documents_by_content_hash())
    wanted = {f.strip() for f in files}
    todo = [
        e
        for e in entries.values()
        if e.sha256 not in have and (not wanted or e.file in wanted)
    ]
    unknown = sorted(wanted - {e.file for e in entries.values()})
    if unknown:
        eprint(f"not in manifest: {unknown[0]}")
        return 2
    for e in todo:
        known = store.active_document_by_name(PurePosixPath(e.file).name)
        action = "new version of " + str(known[0]) if known else "NO document"
        print(f"{e.file}\t{e.source_url}\t{action}")
    if dry_run or not todo:
        eprint(f"{len(todo)} manifest entr(ies) without a document (dry run)")
        return 0
    client, _ = make_qdrant(settings)
    failed = 0
    done = 0
    http = httpx.AsyncClient(
        timeout=httpx.Timeout(60.0, connect=10.0),
        follow_redirects=True,
        max_redirects=3,
    )
    closer: Callable[[], Awaitable[None]] | None = None
    try:
        indexer, closer = make_text_indexer(settings, client)
        for e in todo:
            filename = PurePosixPath(e.file).name
            known = store.active_document_by_name(filename)
            if known is None or not e.source_url:
                eprint(f"skipped {e.file}: no existing document or url")
                failed += 1
                continue
            try:
                body = await _download(http, e.source_url)
                if not body.startswith(b"%PDF") or validate_upload(
                    filename=filename, content_type="application/pdf", body=body
                ):
                    raise ValueError("not a valid PDF")
                sha = sha256_bytes(body)
                doc_id, old_hash = known
                chunks = 0
                if sha != old_hash:
                    chunks = await _index_new_version(
                        settings, store, indexer, doc_id, e, filename, body, sha
                    )
                _write_file(manifest, e.file, body)
                _write_manifest(manifest, e.file, sha, len(body))
                done += 1
                print(f"refetched {e.file} -> {doc_id} ({chunks} chunks)")
            except (httpx.HTTPError, ValueError, IndexingError, OSError) as exc:
                eprint(f"failed {e.file}: {type(exc).__name__}")
                failed += 1
            except Exception as exc:  # parse errors etc.: keep going, report
                eprint(f"failed {e.file}: {type(exc).__name__}")
                failed += 1
        return 1 if failed else 0
    except RuntimeError as exc:
        eprint(str(exc))
        return 2
    finally:
        eprint(f"{done} of {len(todo)} refetched, {failed} failed")
        await http.aclose()
        if closer is not None:
            await closer()
        await client.close()
