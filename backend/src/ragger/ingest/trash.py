"""Document trash: soft delete, restore, purge (ING-10)."""

from __future__ import annotations

from uuid import UUID

from ragger.app_state import AppState
from ragger.contracts.index import IndexingError
from ragger.db.store import LOCAL_OWNER, utc_now


async def _set_searchable(state: AppState, doc_id: UUID, searchable: bool) -> None:
    indexer = state.indexer
    if hasattr(indexer, "set_document_searchable"):
        try:
            await indexer.set_document_searchable(doc_id, searchable=searchable)
        except IndexingError:
            pass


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


async def soft_delete_document(state: AppState, doc_id: UUID) -> None:
    deleted_at = utc_now()
    if not state.store.soft_delete_document(doc_id, LOCAL_OWNER, deleted_at=deleted_at):
        if not state.store.document_owned_by(doc_id, LOCAL_OWNER):
            raise LookupError("not_found")
        raise ValueError("already_in_trash")
    await _set_searchable(state, doc_id, False)


async def restore_document(state: AppState, doc_id: UUID) -> None:
    if not state.store.restore_document(doc_id, LOCAL_OWNER):
        if not state.store.document_owned_by(doc_id, LOCAL_OWNER):
            raise LookupError("not_found")
        raise ValueError("not_in_trash")
    await _set_searchable(state, doc_id, True)


async def purge_document(state: AppState, doc_id: UUID) -> None:
    if not state.store.document_owned_by(doc_id, LOCAL_OWNER):
        raise LookupError("not_found")
    await _delete_index_chunks(state, doc_id)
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
    for doc_id in doc_ids:
        await purge_document(state, doc_id)
    return len(doc_ids)
