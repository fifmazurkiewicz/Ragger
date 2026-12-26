"""Document trash: soft delete, restore, purge (ING-10)."""

from __future__ import annotations

import logging
from typing import Protocol
from uuid import UUID

from ragger.app_state import AppState
from ragger.contracts.index import IndexingError
from ragger.db.store import LOCAL_OWNER, utc_now

LOGGER = logging.getLogger(__name__)


class AnalysisCanceller(Protocol):
    async def cancel_document_sessions(self, doc_id: str) -> int: ...


async def _set_searchable(state: AppState, doc_id: UUID, searchable: bool) -> None:
    """Strict: an index failure propagates (IndexingError), never reports success."""
    indexer = state.indexer
    if hasattr(indexer, "set_document_searchable"):
        await indexer.set_document_searchable(doc_id, searchable=searchable)


async def _delete_index_chunks(
    state: AppState, doc_id: UUID, *, strict: bool = False
) -> None:
    indexer = state.indexer
    if hasattr(indexer, "delete_document_chunks"):
        try:
            await indexer.delete_document_chunks(doc_id)
        except IndexingError:
            if strict:
                raise
    store = getattr(indexer, "chunks", None)
    if isinstance(store, dict):
        for chunk_id in [cid for cid, c in store.items() if c.doc_id == doc_id]:
            store.pop(chunk_id, None)


async def soft_delete_document(
    state: AppState, doc_id: UUID, analysis: AnalysisCanceller | None = None
) -> None:
    """Trash a document; SQLite and the index stay consistent.

    The row is marked first (an indexing job finishing now sees the trash), then
    the chunks are hidden. If hiding fails the mark is reverted and IndexingError
    is raised: the caller gets a 5xx and may retry, nothing is half-deleted."""
    deleted_at = utc_now()
    if not state.store.soft_delete_document(doc_id, LOCAL_OWNER, deleted_at=deleted_at):
        if not state.store.document_owned_by(doc_id, LOCAL_OWNER):
            raise LookupError("not_found")
        raise ValueError("already_in_trash")
    try:
        if analysis is not None:
            await analysis.cancel_document_sessions(str(doc_id))
        await _set_searchable(state, doc_id, False)
    except Exception:
        state.store.restore_document(doc_id, LOCAL_OWNER)
        raise


async def restore_document(state: AppState, doc_id: UUID) -> None:
    if not state.store.restore_document(doc_id, LOCAL_OWNER):
        if not state.store.document_owned_by(doc_id, LOCAL_OWNER):
            raise LookupError("not_found")
        raise ValueError("not_in_trash")
    try:
        await _set_searchable(state, doc_id, True)
    except Exception:
        # still hidden in the index: keep the row in the trash too
        state.store.soft_delete_document(doc_id, LOCAL_OWNER, deleted_at=utc_now())
        raise


async def purge_document(
    state: AppState, doc_id: UUID, analysis: AnalysisCanceller | None = None
) -> None:
    if not state.store.document_owned_by(doc_id, LOCAL_OWNER):
        raise LookupError("not_found")
    if analysis is not None:
        await analysis.cancel_document_sessions(str(doc_id))
    # strict + index first: the row survives an index failure, so a retry is possible.
    # Deleting by doc_id also removes the analysis layer (hidden and published).
    await _delete_index_chunks(state, doc_id, strict=True)
    from ragger.storage import remove_pdf

    remove_pdf(state.settings, doc_id)
    if not state.store.purge_document(doc_id, LOCAL_OWNER):
        raise LookupError("not_found")


async def purge_group_documents(state: AppState, group_id: str) -> int:
    doc_ids = state.store.document_ids_for_group(group_id)
    from ragger.storage import remove_pdf

    for doc_id in doc_ids:
        # strict: gdy indeks zawiedzie, nie kasujemy wiersza dokumentu (możliwy retry)
        await _delete_index_chunks(state, doc_id, strict=True)
        remove_pdf(state.settings, doc_id)
        state.store.purge_document_any_owner(doc_id)
    return len(doc_ids)


async def purge_expired_trash(state: AppState) -> int:
    doc_ids = state.store.expired_trash_doc_ids()
    purged = 0
    for doc_id in doc_ids:
        try:
            await purge_document(state, doc_id)
        except IndexingError:
            LOGGER.warning("trash purge deferred, index unavailable doc_id=%s", doc_id)
            continue
        purged += 1
    return purged
