"""Slug-title fallback backfill (no content-derived titles; RG-manifest-titles)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from ragger.db.store import IngestStore
from ragger.title_backfill import plan_title_backfill

PDF_WITH_TITLE = b"%PDF-1.4\n/Title (Tytul z metadanych)"


def _store(tmp_path: Path) -> IngestStore:
    (tmp_path / "sqlite").mkdir(exist_ok=True)
    store = IngestStore(tmp_path / "sqlite" / "ragger.db")
    store.init_schema()
    return store


def _add(store: IngestStore, data: Path, filename: str, title: str, body: bytes):
    doc_id = uuid4()
    key = f"pdfs/{doc_id}.pdf"
    (data / "pdfs").mkdir(parents=True, exist_ok=True)
    (data / key).write_bytes(body)
    store.queue_document(
        doc_id=doc_id,
        job_id=uuid4(),
        batch_id=uuid4(),
        filename=filename,
        title=title,
        content_hash="0" * 64,
        storage_key=key,
        created_at=datetime.now(UTC),
        group_ids=[],
        metadata={},
    )
    return doc_id


def test_slug_titles_use_file_metadata_then_humanized_name_not_content(tmp_path):
    store = _store(tmp_path)
    _add(store, tmp_path, "a-b.pdf", "a-b", PDF_WITH_TITLE)
    _add(store, tmp_path, "e-f.pdf", "e-f", "%PDF-1.4\n# Nagłówek z treści".encode())
    titles = sorted(new for _, _, new in plan_title_backfill(store, tmp_path))
    assert titles == ["E f", "Tytul z metadanych"]


def test_curated_titles_are_kept_and_second_run_is_empty(tmp_path):
    store = _store(tmp_path)
    slug_doc = _add(store, tmp_path, "a-b.pdf", "a-b", b"%PDF-1.4")
    _add(store, tmp_path, "c-d.pdf", "Ręcznie nadany tytuł", b"%PDF-1.4")
    [(doc, _, new)] = plan_title_backfill(store, tmp_path)
    assert doc == slug_doc
    store.update_document_title(doc, new)
    assert plan_title_backfill(store, tmp_path) == []
