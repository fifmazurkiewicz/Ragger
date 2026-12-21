"""Trwały stan plików PDF i DOCX (SH-11, REV-06, RG-docx-ingest)."""

from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path
from uuid import UUID

from ragger.config import Settings

PDF_SIGNATURE = b"%PDF"
MIME_PDF = "application/pdf"
MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
DOCX_SUFFIX = ".docx"
PDF_SUFFIX = ".pdf"

# DOCX is a ZIP: bound what a hostile archive can make the parser inflate.
DOCX_MAX_ENTRIES = 2000
DOCX_MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
_ZIP_MAGIC = b"PK\x03\x04"
_CHUNK = 1024 * 1024


def ensure_data_dirs(settings: Settings) -> None:
    settings.pdfs_dir().mkdir(parents=True, exist_ok=True)
    settings.sqlite_path().parent.mkdir(parents=True, exist_ok=True)
    settings.resolved_bm25_dictionary_path().parent.mkdir(parents=True, exist_ok=True)


def document_suffix(filename: str) -> str:
    """`.docx` for a Word file name, `.pdf` for everything else (legacy default)."""
    return DOCX_SUFFIX if filename.lower().endswith(DOCX_SUFFIX) else PDF_SUFFIX


def pdf_storage_path(
    settings: Settings, doc_id: UUID, suffix: str = PDF_SUFFIX
) -> Path:
    base = settings.pdfs_dir().resolve()
    path = (base / f"{doc_id}{suffix}").resolve()
    if path.parent != base:
        raise ValueError("storage path escapes pdfs dir")
    return path


def storage_key_for(doc_id: UUID, suffix: str = PDF_SUFFIX) -> str:
    return f"pdfs/{doc_id}{suffix}"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_upload(
    *, filename: str, content_type: str | None, body: bytes
) -> str | None:
    """Validate a PDF or DOCX upload (chosen by extension); error code or None."""
    if document_suffix(filename) == DOCX_SUFFIX:
        return validate_docx_upload(
            filename=filename, content_type=content_type, body=body
        )
    return validate_pdf_upload(filename=filename, content_type=content_type, body=body)


def _safe_name(filename: str) -> bool:
    name = Path(filename).name
    return (
        bool(name)
        and name not in (".", "..")
        and name == filename
        and not ("/" in filename or "\\" in filename)
    )


def validate_docx_upload(
    *, filename: str, content_type: str | None, body: bytes
) -> str | None:
    """Extension + MIME + magic bytes + structure; rejects macros, encryption, bombs."""
    if not _safe_name(filename) or not filename.lower().endswith(DOCX_SUFFIX):
        return "invalid_docx"
    if content_type and content_type.split(";", 1)[0].strip().lower() != MIME_DOCX:
        return "invalid_docx"
    # Encrypted OOXML is an OLE container (D0CF11E0), not a ZIP: fails here too.
    if not body.startswith(_ZIP_MAGIC):
        return "invalid_docx"
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            infos = archive.infolist()
            if len(infos) > DOCX_MAX_ENTRIES:
                return "invalid_docx"
            names = {i.filename for i in infos}
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                return "invalid_docx"
            if any(i.flag_bits & 0x1 for i in infos):
                return "invalid_docx"  # encrypted ZIP member
            lowered = [n.lower() for n in names]
            if any("vbaproject" in n or n.endswith(".docm") for n in lowered):
                return "invalid_docx"  # macros
            content_types = archive.read("[Content_Types].xml")
            if b"macroEnabled" in content_types or b"vbaProject" in content_types:
                return "invalid_docx"
            # Count real inflated bytes (headers can lie), stop at the cap.
            total = 0
            for info in infos:
                with archive.open(info) as member:
                    while chunk := member.read(_CHUNK):
                        total += len(chunk)
                        if total > DOCX_MAX_UNCOMPRESSED_BYTES:
                            return "invalid_docx"
    except (zipfile.BadZipFile, RuntimeError, OSError, EOFError, ValueError):
        return "invalid_docx"
    return None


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


def write_pdf(
    settings: Settings, doc_id: UUID, body: bytes, suffix: str = PDF_SUFFIX
) -> Path:
    path = pdf_storage_path(settings, doc_id, suffix)
    path.write_bytes(body)
    return path


def remove_pdf(settings: Settings, doc_id: UUID) -> None:
    for suffix in (PDF_SUFFIX, DOCX_SUFFIX):
        path = pdf_storage_path(settings, doc_id, suffix)
        if path.is_file():
            path.unlink()
