"""Candidates -> golden-vN.yaml (reviewed, or a clearly marked unreviewed draft)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .models import Candidate, GoldenCase, ManifestEntry
from .normalize import normalize
from .store import load_yaml, save_golden
from .validate import PageLookup, Report, check_case, validate_cases

DRAFT_NOTE = (
    "ROBOCZY golden set: kandydaci po automatycznej walidacji cytatu i deduplikacji, "
    "NIEZWERYFIKOWANI przez właściciela. Zastąp go po przeglądzie (ragger-bench review "
    "→ promote)."
)


def is_draft(path: Path) -> bool:
    try:
        data: Any = load_yaml(path) if path.exists() else None
    except yaml.YAMLError as exc:
        raise ValueError(f"{path}: niepoprawny YAML ({type(exc).__name__})") from None
    return isinstance(data, dict) and data.get("status") == "draft"


def promote(
    candidates: list[Candidate],
    out: Path,
    refs: dict[str, ManifestEntry],
    pages: PageLookup,
    version: str = "golden-v1",
    force: bool = False,
    draft_limit: int | None = None,
) -> tuple[int, Report]:
    """Write a golden file; write nothing when the selected cases fail validation.

    Reviewed mode takes accepted candidates. Draft mode (``draft_limit``) takes the first
    ``draft_limit`` non-rejected candidates that pass full validation and marks the file
    ``status: draft`` / ``review_status: pending``. An existing reviewed file is a published
    version and is replaced only with ``force``; a draft may always be replaced.
    """
    if out.exists() and not force and not is_draft(out):
        raise FileExistsError(f"{out} już istnieje: użyj --force albo nowej wersji (--version)")
    if draft_limit is not None:
        if draft_limit < 1:
            raise ValueError("--draft wymaga liczby ≥ 1")
        cases: list[GoldenCase] = []
        seen: set[str] = set()
        for c in candidates:
            if len(cases) >= draft_limit:
                break
            q = normalize(c.case.query)
            if c.review.status == "rejected" or q in seen or check_case(c.case, refs, pages):
                continue
            seen.add(q)
            cases.append(c.case)
    else:
        cases = [c.case for c in candidates if c.review.status == "accepted"]
    if not cases:
        raise ValueError("brak case'ów do zapisania (nic nie zaakceptowano) — plik bez zmian")
    report = validate_cases([c.model_dump(mode="json") for c in cases], refs, pages)
    if report.ok:
        if draft_limit is not None:
            save_golden(
                out, cases, version, status="draft", review_status="pending", note=DRAFT_NOTE
            )
        else:
            save_golden(out, cases, version)
    return len(cases), report
