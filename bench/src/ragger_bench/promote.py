"""Accepted candidates -> golden-vN.yaml."""

from __future__ import annotations

from pathlib import Path

from .models import Candidate, ManifestEntry
from .store import save_golden
from .validate import PageLookup, Report, validate_cases


def promote(
    candidates: list[Candidate],
    out: Path,
    refs: dict[str, ManifestEntry],
    pages: PageLookup,
    version: str = "golden-v1",
    force: bool = False,
) -> tuple[int, Report]:
    """Write accepted cases when all of them pass full validation; otherwise write nothing.

    An existing golden file is a published version: it is replaced only with ``force``.
    """
    if out.exists() and not force:
        raise FileExistsError(f"{out} już istnieje: użyj --force albo nowej wersji (--version)")
    accepted = [c.case for c in candidates if c.review.status == "accepted"]
    report = validate_cases([c.model_dump(mode="json") for c in accepted], refs, pages)
    if report.ok:
        save_golden(out, accepted, version)
    return len(accepted), report
