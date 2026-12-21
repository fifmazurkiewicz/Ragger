"""Re-derive titles of documents still titled by their raw file-name slug."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from ragger.db.store import IngestStore
from ragger.document_title import document_title, humanize_filename, is_filename_title

Change = tuple[UUID, str, str]  # doc_id, old title, new title


def plan_title_backfill(store: IngestStore, data_dir: Path) -> list[Change]:
    """Titles to change. Only slug titles qualify, so a second run finds nothing.

    The stored file is read for PDF/DOCX metadata; a missing file only costs that
    source. Headings need a Docling re-parse and are left to re-ingest.
    """
    base = data_dir.resolve()
    changes: list[Change] = []
    for doc_id, filename, title, storage_key in store.documents_for_title_backfill():
        if not is_filename_title(title, filename):
            continue
        new = humanize_filename(filename)
        path = (base / storage_key).resolve()
        if path.is_relative_to(base) and path.is_file():
            new = document_title(filename, path.read_bytes())
        if new != title:
            changes.append((doc_id, title, new))
    return changes
