"""In-process ingest queue (ING-11: up to 2 parallel jobs)."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from pathlib import Path
from typing import TYPE_CHECKING, Protocol
from uuid import UUID

from ragger.contracts.index import ChunkIndexer, IndexingError
from ragger.contracts.ingest import (
    IngestJobTrace,
    IngestStepMetrics,
    IngestStepRecord,
    JobStatus,
)
from ragger.ingest import ingest_docx, ingest_pdf
from ragger.ingest.chunking import ChunkingError, ChunkingReport, chunk_document
from ragger.ingest.docling import IngestPdfResult
from ragger.ingest.trace import page_text_warnings

if TYPE_CHECKING:
    from ragger.config import Settings
    from ragger.db.store import IngestStore
    from ragger.ingest.hub import JobEventHub

LOGGER = logging.getLogger(__name__)
MAX_PARALLEL_JOBS = 2


class PdfIngestor(Protocol):
    def __call__(
        self, path: Path, /, *, ocr: bool = False, repair_broken: bool = False
    ) -> IngestPdfResult: ...


class IngestWorker:
    def __init__(
        self,
        *,
        store: IngestStore,
        settings: Settings,
        indexer: ChunkIndexer,
        hub: JobEventHub,
        ingest: PdfIngestor = ingest_pdf,
        docx_ingest: PdfIngestor = ingest_docx,
    ) -> None:
        self._store = store
        self._settings = settings
        self._indexer = indexer
        self._hub = hub
        self._ingest = ingest
        self._docx_ingest = docx_ingest
        self._queue: asyncio.Queue[UUID] = asyncio.Queue()
        self._pending: deque[UUID] = deque()
        self._slots = asyncio.Semaphore(MAX_PARALLEL_JOBS)
        self._runner: asyncio.Task[None] | None = None
        self._job_tasks: set[asyncio.Task[None]] = set()
        self._force_ocr: set[UUID] = set()

    def start(self) -> None:
        if self._runner is None:
            self._runner = asyncio.create_task(self._dispatch(), name="ingest-dispatch")

    async def stop(self) -> None:
        if self._runner is None:
            return
        self._runner.cancel()
        try:
            await self._runner
        except asyncio.CancelledError:
            pass
        self._runner = None
        for task in list(self._job_tasks):
            task.cancel()
        if self._job_tasks:
            await asyncio.gather(*self._job_tasks, return_exceptions=True)
        self._job_tasks.clear()

    def queue_position(self, job_id: UUID) -> int | None:
        try:
            return self._pending.index(job_id) + 1
        except ValueError:
            return None

    async def enqueue(self, job_id: UUID, *, force_ocr: bool = False) -> None:
        """Queue a job; ``force_ocr`` runs the D-144 OCR repair below its threshold."""
        if force_ocr:
            self._force_ocr.add(job_id)
        self._pending.append(job_id)
        await self._queue.put(job_id)

    async def _dispatch(self) -> None:
        while True:
            job_id = await self._queue.get()
            task = asyncio.create_task(
                self._run_job(job_id), name=f"ingest-job-{job_id}"
            )
            self._job_tasks.add(task)
            task.add_done_callback(self._job_tasks.discard)

    async def _run_job(self, job_id: UUID) -> None:
        try:
            async with self._slots:
                self._drop_pending(job_id)
                if await self._finish_if_cancelled(job_id, IngestJobTrace()):
                    return
                await self._process(job_id, force_ocr=job_id in self._force_ocr)
        except Exception:
            LOGGER.exception("Unhandled ingest failure for job %s", job_id)
            status = self._store.update_job(
                job_id, status="failed", error_code="interrupted"
            )
            if status is not None:
                await self._hub.publish(status)
        finally:
            self._force_ocr.discard(job_id)
            self._queue.task_done()

    def _drop_pending(self, job_id: UUID) -> None:
        try:
            self._pending.remove(job_id)
        except ValueError:
            pass

    async def _finish_if_cancelled(self, job_id: UUID, trace: IngestJobTrace) -> bool:
        job = self._store.get_job(job_id)
        if job is None:
            return True
        if job.status == "failed" and job.error_code == "cancelled":
            await self._hub.publish(job)
            return True
        if not job.cancel_requested:
            return False
        status = self._store.update_job(
            job_id,
            status="failed",
            error_code="cancelled",
            trace=trace,
            touch_trace=bool(trace.steps),
        )
        if status is not None:
            await self._hub.publish(status)
        return True

    async def _abort_if_trashed(
        self,
        job_id: UUID,
        doc_id: UUID,
        trace: IngestJobTrace,
        *,
        cleanup: bool = False,
    ) -> bool:
        """A document moved to the trash must never become searchable via indexing."""
        if not self._store.document_in_trash(doc_id):
            return False
        if cleanup and hasattr(self._indexer, "delete_document_chunks"):
            try:
                await self._indexer.delete_document_chunks(doc_id)
            except IndexingError:
                # fall back to hiding; purge removes the points later
                if hasattr(self._indexer, "set_document_searchable"):
                    await self._indexer.set_document_searchable(
                        doc_id, searchable=False
                    )
        status = self._store.update_job(
            job_id,
            status="failed",
            error_code="cancelled",
            trace=trace,
            touch_trace=bool(trace.steps),
        )
        if status is not None:
            await self._hub.publish(status)
        return True

    async def _process(self, job_id: UUID, *, force_ocr: bool = False) -> None:
        trace = IngestJobTrace()
        path = self._store.job_doc_path(job_id, self._settings.ragger_data_dir)
        if path is None or not path.is_file():
            status = self._store.update_job(
                job_id, status="failed", error_code="invalid_pdf"
            )
            if status is not None:
                await self._hub.publish(status)
            return

        job = await self._advance(job_id, "parsing", trace=trace)
        if job is None:
            return
        if await self._finish_if_cancelled(job_id, trace):
            return

        parse_started = time.perf_counter()
        try:
            is_docx = path.suffix.lower() == ".docx"
            ingested: IngestPdfResult = await asyncio.to_thread(
                self._docx_ingest if is_docx else self._ingest, path, ocr=False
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
                code = (
                    "invalid_docx" if path.suffix.lower() == ".docx" else "invalid_pdf"
                )
            else:
                code = "parse_failed"
            status = self._fail(job_id, code, trace=trace)
            if status is not None:
                await self._hub.publish(status)
            return

        trace.steps.append(
            IngestStepRecord(
                stage="parsing",
                duration_ms=_elapsed_ms(parse_started),
                metrics=IngestStepMetrics(
                    pages=len(ingested.pages),
                    tables=len(ingested.tables),
                ),
                warnings=list(page_text_warnings(ingested.pages)),
            )
        )

        job = await self._advance(job_id, "chunking", trace=trace)
        if job is None:
            return
        if await self._finish_if_cancelled(job_id, trace):
            return

        chunk_started = time.perf_counter()
        title = self._store.document_title(job.doc_id) or path.suffix[1:].upper()
        group_ids = self._store.document_groups(job.doc_id)
        max_chars = self._settings.chunk_max_text_chars
        ocr_warnings: list[str] = []
        try:
            report = chunk_document(
                job.doc_id,
                ingested,
                title=title,
                group_ids=group_ids,
                max_text_chars=max_chars,
            )
            reason = None if is_docx else report.ocr_repair_reason(force=force_ocr)
            if reason and (force_ocr or self._settings.ingest_ocr_repair):
                report, ocr_warnings = await self._ocr_repair(
                    job, path, report, reason, trace, forced=force_ocr
                )
        except ChunkingError as exc:
            status = self._fail(job_id, exc.code, trace=trace)
            if status is not None:
                await self._hub.publish(status)
            return
        chunks = report.chunks
        for warning in report.warnings:
            LOGGER.warning("chunking warning doc_id=%s %s", job.doc_id, warning)

        trace.steps.append(
            IngestStepRecord(
                stage="chunking",
                duration_ms=_elapsed_ms(chunk_started),
                metrics=IngestStepMetrics(chunks=len(chunks)),
                warnings=[*ocr_warnings, *report.warnings],
            )
        )

        job = await self._advance(job_id, "indexing", trace=trace)
        if job is None:
            return
        if await self._finish_if_cancelled(job_id, trace):
            return

        if await self._abort_if_trashed(job_id, job.doc_id, trace):
            return

        index_started = time.perf_counter()
        try:
            if hasattr(self._indexer, "delete_document_chunks"):
                await self._indexer.delete_document_chunks(job.doc_id)
            await self._indexer.index_chunks(chunks)
            # Trashed while we were writing: the trash call may have hidden nothing
            # yet, so remove what we just wrote instead of leaving it searchable.
            if await self._abort_if_trashed(job_id, job.doc_id, trace, cleanup=True):
                return
            metadata = self._store.document_metadata(job.doc_id)
            if metadata and hasattr(self._indexer, "set_document_metadata"):
                await self._indexer.set_document_metadata(job.doc_id, metadata)
        except IndexingError as exc:
            status = self._fail(job_id, exc.code, trace=trace)
            if status is not None:
                await self._hub.publish(status)
            return

        trace.steps.append(
            IngestStepRecord(
                stage="indexing",
                duration_ms=_elapsed_ms(index_started),
                metrics=IngestStepMetrics(chunks=len(chunks)),
                warnings=[],
            )
        )

        status = self._store.update_job(
            job_id,
            status="completed",
            chunks_count=len(chunks),
            error_code=None,
            trace=trace,
            touch_trace=True,
        )
        if status is not None:
            await self._hub.publish(status)

    async def _ocr_repair(
        self,
        job: JobStatus,
        path: Path,
        report: ChunkingReport,
        reason: str,
        trace: IngestJobTrace,
        *,
        forced: bool = False,
    ) -> tuple[ChunkingReport, list[str]]:
        """D-144: re-parse with OCR of broken pages; keep the result with more text."""
        mark = ":forced=1" if forced else ""
        started = time.perf_counter()
        title = self._store.document_title(job.doc_id) or path.suffix[1:].upper()
        try:
            repaired = await asyncio.to_thread(
                self._ingest, path, ocr=False, repair_broken=True
            )
            candidate = chunk_document(
                job.doc_id,
                repaired,
                title=title,
                group_ids=self._store.document_groups(job.doc_id),
                max_text_chars=self._settings.chunk_max_text_chars,
            )
        except Exception as exc:
            LOGGER.warning(
                "OCR repair failed for doc %s (%s)", job.doc_id, type(exc).__name__
            )
            return report, [f"ocr_repair_failed:{reason}:{type(exc).__name__}{mark}"]
        before = sum(len(c.text) for c in report.chunks)
        after = sum(len(c.text) for c in candidate.chunks)
        used = after > before
        verdict = "used" if used else "discarded"
        outcome = (
            f"ocr_repair_{verdict}:{reason}:chunks={len(report.chunks)}->"
            f"{len(candidate.chunks)}:chars={before}->{after}{mark}"
        )
        trace.steps.append(
            IngestStepRecord(
                stage="parsing",
                duration_ms=_elapsed_ms(started),
                metrics=IngestStepMetrics(
                    pages=len(repaired.pages), tables=len(repaired.tables)
                ),
                warnings=[outcome],
            )
        )
        return (candidate if used else report), [outcome]

    def _fail(
        self, job_id: UUID, error_code: str, *, trace: IngestJobTrace
    ) -> JobStatus | None:
        known = (
            "invalid_pdf",
            "parse_failed",
            "ingest_unavailable",
            "index_unavailable",
            "embedding_unavailable",
            "interrupted",
            "cancelled",
        )
        code = error_code if error_code in known else "parse_failed"
        return self._store.update_job(
            job_id,
            status="failed",
            error_code=code,
            trace=trace,
            touch_trace=bool(trace.steps),
        )

    async def _advance(
        self, job_id: UUID, status: str, *, trace: IngestJobTrace
    ) -> JobStatus | None:
        updated = self._store.update_job(
            job_id,
            status=status,
            error_code=None,
            trace=trace,
            touch_trace=bool(trace.steps),
        )
        if updated is not None:
            await self._hub.publish(updated)
        return updated


def _elapsed_ms(started: float) -> int:
    return max(0, int((time.perf_counter() - started) * 1000))
