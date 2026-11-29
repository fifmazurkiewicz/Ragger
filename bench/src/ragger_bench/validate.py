"""Golden set / candidate file validation (QA-03)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .models import GoldenCase, Kind, ManifestEntry
from .normalize import contains_quote, normalize
from .store import load_pages, load_yaml

PageLookup = Callable[[str, int], str | None]
"""(doc_id, page) -> page text, or None when the page cache is missing."""


@dataclass
class Report:
    errors: list[tuple[str, str]] = field(default_factory=list)  # (case id or #index, message)
    checked: int = 0

    @property
    def ok(self) -> bool:
        return not self.errors

    def add(self, where: str, message: str) -> None:
        self.errors.append((where, message))


class PageCache:
    """Lazy reader of bench/corpus/pages/<doc>.json."""

    def __init__(self, pages_dir: Path) -> None:
        self.pages_dir = pages_dir
        self._docs: dict[str, dict[int, str] | None] = {}

    def __call__(self, doc_id: str, page: int) -> str | None:
        if doc_id not in self._docs:
            try:
                self._docs[doc_id] = load_pages(self.pages_dir, doc_id)
            except FileNotFoundError:
                self._docs[doc_id] = None
        pages = self._docs[doc_id]
        if pages is None:
            return None
        return pages.get(page, "")


def format_pydantic(err: ValidationError) -> list[str]:
    out = []
    for e in err.errors():
        loc = ".".join(str(p) for p in e["loc"])
        out.append(f"{loc}: {e['msg']}" if loc else str(e["msg"]))
    return out


def check_case(
    case: GoldenCase,
    refs: dict[str, ManifestEntry],
    pages: PageLookup | None,
) -> list[str]:
    """Cross-document rules for one parsed case; ``pages=None`` skips the quote check."""
    problems: list[str] = []
    banks: set[str] = set()
    for i, ev in enumerate(case.expected_evidence):
        doc = refs.get(ev.doc)
        if doc is None:
            problems.append(
                f"expected_evidence[{i}]: dokument '{ev.doc}' nie istnieje w manifeście"
            )
            continue
        banks.add(doc.bank)
        if ev.page > doc.pages:
            problems.append(
                f"expected_evidence[{i}]: strona {ev.page} > liczba stron {doc.pages} ({doc.id})"
            )
            continue
        if pages is None:
            continue
        text = pages(doc.id, ev.page)
        if text is None:
            problems.append(
                f"expected_evidence[{i}]: brak tekstu stron dla '{doc.id}' (uruchom extract)"
            )
        elif not contains_quote(text, ev.quote):
            problems.append(
                f"expected_evidence[{i}]: cytat nie występuje na stronie {ev.page} ({doc.id})"
            )
    if case.kind is Kind.COMPARISON and len(banks) < 2:
        problems.append("comparison wymaga dowodów z co najmniej 2 różnych banków")
    return problems


def parse_case(raw: Any) -> tuple[GoldenCase | None, list[str]]:
    try:
        return GoldenCase.model_validate(raw), []
    except ValidationError as err:
        return None, format_pydantic(err)


def raw_cases(data: Any) -> list[Any]:
    """Accept a golden file ({cases: [...]}) or a candidate file ({candidates: [{case}]})."""
    if not isinstance(data, dict):
        raise ValueError("plik musi zawierać mapę z kluczem 'cases' albo 'candidates'")
    if "cases" in data:
        return list(data["cases"] or [])
    if "candidates" in data:
        return [c.get("case") if isinstance(c, dict) else c for c in data["candidates"] or []]
    raise ValueError("plik musi zawierać klucz 'cases' albo 'candidates'")


def validate_cases(
    items: Iterable[Any],
    refs: dict[str, ManifestEntry],
    pages: PageLookup | None,
) -> Report:
    report = Report()
    seen_ids: dict[str, int] = {}
    seen_queries: dict[str, str] = {}
    for index, raw in enumerate(items):
        report.checked += 1
        where = raw.get("id", f"#{index}") if isinstance(raw, dict) else f"#{index}"
        case, problems = parse_case(raw)
        for p in problems:
            report.add(str(where), p)
        if case is None:
            continue
        if case.id in seen_ids:
            report.add(case.id, f"zduplikowane id (pierwsze wystąpienie: #{seen_ids[case.id]})")
        else:
            seen_ids[case.id] = index
        q = normalize(case.query)
        if q in seen_queries:
            report.add(case.id, f"to samo pytanie co '{seen_queries[q]}'")
        else:
            seen_queries[q] = case.id
        for p in check_case(case, refs, pages):
            report.add(case.id, p)
    return report


def validate_file(
    path: Path,
    refs: dict[str, ManifestEntry],
    pages: PageLookup | None,
) -> Report:
    return validate_cases(raw_cases(load_yaml(path)), refs, pages)
