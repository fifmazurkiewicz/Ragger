"""Docling -> per-page markdown cache (bench/corpus/pages/<doc>.json)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from ragger_docling.convert import convert_pdf, pages_markdown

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


def docling_pages(pdf: Path, page_count: int) -> dict[int, str]:  # pragma: no cover - heavy
    pages = pages_markdown(convert_pdf(pdf))
    missing = [n for n in range(1, page_count + 1) if n not in pages]
    if missing:
        raise ValueError(f"{pdf.name}: manifest oczekuje {page_count} stron, brakuje {missing}")
    return pages


def extract(entry: ManifestEntry, corpus_dir: Path, pages_dir: Path, force: bool = False) -> bool:
    """Return True when the cache was (re)built."""
    target = pages_dir / f"{entry.id}.json"
    pdf = verify_pdf(entry, corpus_dir)
    if target.exists() and not force:
        return False
    save_pages(pages_dir, entry.id, docling_pages(pdf, entry.pages))
    return True
