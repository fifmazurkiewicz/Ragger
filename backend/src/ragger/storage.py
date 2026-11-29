"""Trwały stan plików PDF (SH-11, REV-06)."""

from __future__ import annotations

import hashlib
from pathlib import Path
from uuid import UUID

from ragger.config import Settings

PDF_SIGNATURE = b"%PDF"
MIME_PDF = "application/pdf"


def ensure_data_dirs(settings: Settings) -> None:
    settings.pdfs_dir().mkdir(parents=True, exist_ok=True)
    settings.sqlite_path().parent.mkdir(parents=True, exist_ok=True)
    settings.resolved_bm25_dictionary_path().parent.mkdir(parents=True, exist_ok=True)


def pdf_storage_path(settings: Settings, doc_id: UUID) -> Path:
    base = settings.pdfs_dir().resolve()
    path = (base / f"{doc_id}.pdf").resolve()
    if path.parent != base:
        raise ValueError("storage path escapes pdfs dir")
    return path


def storage_key_for(doc_id: UUID) -> str:
    return f"pdfs/{doc_id}.pdf"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_pdf_upload(
    *, filename: str, content_type: str | None, body: bytes
) -> str | None:
    """Return rejection error code, or None when the file may be queued."""
    name = Path(filename).name
    if (
        not name
        or name in (".", "..")
        or name != filename
        or "/" in filename
        or "\\" in filename
    ):
        return "invalid_pdf"
    if content_type and content_type.split(";", 1)[0].strip().lower() != MIME_PDF:
        return "invalid_pdf"
    if not body.startswith(PDF_SIGNATURE):
        return "invalid_pdf"
    return None


def write_pdf(settings: Settings, doc_id: UUID, body: bytes) -> Path:
    path = pdf_storage_path(settings, doc_id)
    path.write_bytes(body)
    return path


def remove_pdf(settings: Settings, doc_id: UUID) -> None:
    path = pdf_storage_path(settings, doc_id)
    if path.is_file():
        path.unlink()
