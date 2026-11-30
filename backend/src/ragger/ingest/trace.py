"""ING-08: helpers for per-job ingest step traces."""

from __future__ import annotations

from collections.abc import Mapping

_MIN_PAGE_TEXT = 8


def page_text_warnings(pages: Mapping[int, str]) -> tuple[str, ...]:
    """Flag pages with little extractable text (OCR may help)."""
    empty = [page for page, text in pages.items() if len(text.strip()) < _MIN_PAGE_TEXT]
    if not empty:
        return ()
    labels = ", ".join(str(p) for p in sorted(empty)[:8])
    suffix = "…" if len(empty) > 8 else ""
    return (f"pages_without_text:{labels}{suffix}",)
