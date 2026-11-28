"""Docling -> per-page markdown cache (bench/corpus/pages/<doc>.json)."""

from __future__ import annotations

import functools
import hashlib
from pathlib import Path
from typing import Any

from .models import ManifestEntry
from .store import save_pages


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def verify_pdf(entry: ManifestEntry, corpus_dir: Path) -> Path:
    path = corpus_dir / entry.file
    if not path.is_file():
        raise FileNotFoundError(f"brak pliku {path} (pobierz korpus wg manifestu)")
    actual = sha256_of(path)
    if actual != entry.sha256:
        raise ValueError(f"{entry.file}: sha256 {actual} różni się od manifestu {entry.sha256}")
    return path


@functools.cache
def _converter() -> Any:  # pragma: no cover - heavy; one instance keeps models loaded
    try:
        from docling.document_converter import DocumentConverter
    except ImportError as exc:
        raise RuntimeError("Docling nie jest zainstalowany: uv sync --extra extract") from exc
    return DocumentConverter()


def docling_pages(pdf: Path, page_count: int) -> dict[int, str]:  # pragma: no cover - heavy
    doc = _converter().convert(str(pdf)).document
    return {n: doc.export_to_markdown(page_no=n) for n in range(1, page_count + 1)}


def extract(entry: ManifestEntry, corpus_dir: Path, pages_dir: Path, force: bool = False) -> bool:
    """Return True when the cache was (re)built."""
    target = pages_dir / f"{entry.id}.json"
    pdf = verify_pdf(entry, corpus_dir)
    if target.exists() and not force:
        return False
    save_pages(pages_dir, entry.id, docling_pages(pdf, entry.pages))
    return True
