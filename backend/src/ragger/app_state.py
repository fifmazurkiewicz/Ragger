"""Application wiring for ingest API."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ragger.config import Settings
from ragger.contracts.chunks import Chunk
from ragger.contracts.index import ChunkIndexer
from ragger.db.store import IngestStore
from ragger.index.memory import MemoryChunkIndexer
from ragger.ingest.hub import JobEventHub
from ragger.ingest.worker import IngestWorker
from ragger.observability import Tracer, build_tracer
from ragger.storage import ensure_data_dirs

if TYPE_CHECKING:
    from uuid import UUID


@dataclass
class AppState:
    settings: Settings
    store: IngestStore
    indexer: ChunkIndexer
    hub: JobEventHub
    worker: IngestWorker
    tracer: Tracer

    def chunks_for_document(self, doc_id: UUID) -> list[Chunk]:
        store = getattr(self.indexer, "chunks", None)
        if not isinstance(store, dict):
            return []
        items = [c for c in store.values() if c.doc_id == doc_id]
        return sorted(items, key=lambda c: (c.page, c.chunk_id))

    def document_indexed(self, doc_id: UUID) -> bool:
        store = getattr(self.indexer, "chunks", None)
        if isinstance(store, dict):
            return any(c.doc_id == doc_id for c in store.values())
        job = self.store.latest_job_for_doc(doc_id)
        if (
            getattr(self.indexer, "ready", False)
            and job is not None
            and job.status == "completed"
            and job.chunks_count > 0
        ):
            return True
        return False


def build_state(
    settings: Settings | None = None,
    indexer: ChunkIndexer | None = None,
    tracer: Tracer | None = None,
) -> AppState:
    resolved = settings or Settings()
    ensure_data_dirs(resolved)
    store = IngestStore(resolved.sqlite_path())
    store.init_schema()
    store.fail_incomplete_jobs()
    idx = indexer if indexer is not None else MemoryChunkIndexer()
    hub = JobEventHub()
    resolved_tracer = tracer if tracer is not None else build_tracer(resolved)
    worker = IngestWorker(
        store=store,
        settings=resolved,
        indexer=idx,
        hub=hub,
        tracer=resolved_tracer,
    )
    return AppState(
        settings=resolved,
        store=store,
        indexer=idx,
        hub=hub,
        worker=worker,
        tracer=resolved_tracer,
    )
