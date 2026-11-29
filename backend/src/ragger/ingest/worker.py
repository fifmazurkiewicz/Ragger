"""In-process ingest queue (one job at a time in R0)."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Protocol
from uuid import UUID

from ragger.contracts.index import ChunkIndexer, IndexingError
from ragger.contracts.ingest import JobStatus
from ragger.ingest import ingest_pdf, structural_chunks
from ragger.ingest.chunking import ChunkingError
from ragger.ingest.docling import IngestPdfResult
from ragger.monitoring import (
    capture_job_failure,
    capture_provider_unavailable,
    capture_unexpected,
)

if TYPE_CHECKING:
    from ragger.config import Settings
    from ragger.db.store import IngestStore
    from ragger.ingest.hub import JobEventHub

LOGGER = logging.getLogger(__name__)


class PdfIngestor(Protocol):
    def __call__(self, pdf: Path, *, ocr: bool = False) -> IngestPdfResult: ...


class IngestWorker:
    def __init__(
        self,
        *,
        store: IngestStore,
        settings: Settings,
        indexer: ChunkIndexer,
        hub: JobEventHub,
        ingest: PdfIngestor = ingest_pdf,
    ) -> None:
        self._store = store
        self._settings = settings
        self._indexer = indexer
        self._hub = hub
        self._ingest = ingest
        self._queue: asyncio.Queue[UUID] = asyncio.Queue()
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="ingest-worker")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        self._task = None

    async def enqueue(self, job_id: UUID) -> None:
        await self._queue.put(job_id)

    async def _run(self) -> None:
        while True:
            job_id = await self._queue.get()
            try:
                await self._process(job_id)
            except Exception as exc:
                LOGGER.exception("Unhandled ingest failure for job %s", job_id)
                capture_unexpected(exc, component="ingest")
                status = self._store.update_job(
                    job_id, status="failed", error_code="interrupted"
                )
                if status is not None:
                    await self._hub.publish(status)
            finally:
                self._queue.task_done()

    async def _process(self, job_id: UUID) -> None:
        path = self._store.job_doc_path(job_id, self._settings.ragger_data_dir)
        if path is None or not path.is_file():
            status = self._store.update_job(
                job_id, status="failed", error_code="invalid_pdf"
            )
            if status is not None:
                await self._hub.publish(status)
            return

        job = await self._advance(job_id, "parsing")
        if job is None:
            return

        try:
            ingested: IngestPdfResult = await asyncio.to_thread(
                self._ingest, path, ocr=False
            )
        except Exception as exc:
            LOGGER.warning(
                "Ingest parse failure for job %s (%s)",
                job_id,
                type(exc).__name__,
            )
            if isinstance(exc, ImportError) or (
                isinstance(exc, RuntimeError) and "Docling" in str(exc)
            ):
                code = "ingest_unavailable"
            elif isinstance(exc, FileNotFoundError):
                code = "invalid_pdf"
            else:
                code = "parse_failed"
            if code != "invalid_pdf":  # bad input is a product state, not an incident
                capture_job_failure(code, stage="parsing", exc=exc)
            status = self._store.update_job(job_id, status="failed", error_code=code)
            if status is not None:
                await self._hub.publish(status)
            return

        job = await self._advance(job_id, "chunking")
        if job is None:
            return

        title = self._store.document_title(job.doc_id) or "PDF"
        try:
            chunks = structural_chunks(job.doc_id, ingested, title=title)
        except ChunkingError as exc:
            status = self._store.update_job(
                job_id, status="failed", error_code=exc.code
            )
            if status is not None:
                await self._hub.publish(status)
            return

        job = await self._advance(job_id, "indexing")
        if job is None:
            return

        try:
            await self._indexer.index_chunks(chunks)
        except IndexingError as exc:
            capture_provider_unavailable(
                "openrouter" if exc.code == "embedding_unavailable" else "qdrant",
                code=exc.code,
            )
            status = self._store.update_job(
                job_id, status="failed", error_code=exc.code
            )
            if status is not None:
                await self._hub.publish(status)
            return

        status = self._store.update_job(
            job_id,
            status="completed",
            chunks_count=len(chunks),
            error_code=None,
        )
        if status is not None:
            await self._hub.publish(status)

    async def _advance(self, job_id: UUID, status: str) -> JobStatus | None:
        updated = self._store.update_job(job_id, status=status, error_code=None)
        if updated is not None:
            await self._hub.publish(updated)
        return updated
