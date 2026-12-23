"""D-142: report live documents without a group (never deletes anything)."""

from __future__ import annotations

import logging

from ragger.db.store import IngestStore

LOGGER = logging.getLogger(__name__)


def report_documents_without_group(store: IngestStore) -> list[str]:
    """Log one WARNING with the count and doc_ids; only the owner deletes them."""
    doc_ids = [str(d) for d in store.active_documents_without_group()]
    if doc_ids:
        LOGGER.warning(
            "documents_without_group count=%d candidates_for_owner_deletion doc_ids=%s",
            len(doc_ids),
            ",".join(doc_ids),
        )
    return doc_ids
