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
from ragger.observability import EmbeddingUsage, Trace, Tracer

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
        tracer: Tracer | None = None,
    ) -> None:
        self._store = store
        self._settings = settings
        self._indexer = indexer
        self._hub = hub
        self._ingest = ingest
        self._tracer = tracer or Tracer(None)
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
            trace = self._tracer.trace("ingest.job", job_id=str(job_id))
            try:
                await self._process(job_id, trace)
            except Exception:
                LOGGER.exception("Unhandled ingest failure for job %s", job_id)
                status = self._store.update_job(
                    job_id, status="failed", error_code="interrupted"
                )
                if status is not None:
                    await self._hub.publish(status)
            finally:
                self._finish_trace(job_id, trace)
                self._queue.task_done()

    def _finish_trace(self, job_id: UUID, trace: Trace) -> None:
        """Final status, counts and error code only; never raises."""
        try:
            job = self._store.get_job(job_id)
            if job is None:
                trace.end(status="missing")
            else:
                trace.end(
                    status=job.status,
                    error_code=job.error_code,
                    chunks_count=job.chunks_count,
                )
        except Exception as exc:
            LOGGER.warning("Trace finish failed: %s", type(exc).__name__)

    async def _process(self, job_id: UUID, trace: Trace) -> None:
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
        trace.update(doc_id=str(job.doc_id))

        try:
            with trace.span("parsing") as span:
                ingested: IngestPdfResult = await asyncio.to_thread(
                    self._ingest, path, ocr=False
                )
                span.set(pages=len(ingested.pages), tables=len(ingested.tables))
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
            status = self._store.update_job(job_id, status="failed", error_code=code)
            if status is not None:
                await self._hub.publish(status)
            return

        job = await self._advance(job_id, "chunking")
        if job is None:
            return

        title = self._store.document_title(job.doc_id) or "PDF"
        try:
            with trace.span("chunking") as span:
                chunks = structural_chunks(job.doc_id, ingested, title=title)
                span.set(chunks=len(chunks))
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
            with trace.span("indexing") as span:
                await self._indexer.index_chunks(chunks)
                span.set(chunks=len(chunks))
            usage = getattr(self._indexer, "last_embedding_usage", None)
            if isinstance(usage, EmbeddingUsage):
                trace.embedding(usage, chunks=len(chunks))
        except IndexingError as exc:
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
