"""RT-03: compare golden ``query_class`` with ``/v1/search`` response."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TypedDict

from .models import GoldenCase, QueryClass
from .search import SearchResponse


class RouterMismatch(TypedDict):
    case_id: str
    expected: str
    actual: str
    query_prefix: str


class RouterAggregate(TypedDict):
    labeled: int
    correct: int
    accuracy: float
    by_expected: dict[str, dict[str, int]]
    mismatches: list[RouterMismatch]


@dataclass(frozen=True, slots=True)
class RouterOutcome:
    case_id: str
    expected: str
    actual: str
    match: bool
    query_prefix: str = ""


def evaluate_router_case(case: GoldenCase, response: SearchResponse) -> RouterOutcome:
    expected = case.query_class.value
    actual = response.query_class
    return RouterOutcome(
        case_id=case.id,
        expected=expected,
        actual=actual,
        match=expected == actual,
        query_prefix=case.query[:80],
    )


def empty_router_aggregate() -> RouterAggregate:
    return RouterAggregate(
        labeled=0,
        correct=0,
        accuracy=0.0,
        by_expected={c.value: {"total": 0, "correct": 0} for c in QueryClass},
        mismatches=[],
    )


def aggregate_router(outcomes: list[RouterOutcome]) -> RouterAggregate:
    total = len(outcomes)
    correct = sum(1 for row in outcomes if row.match)
    mismatches: list[RouterMismatch] = []
    for outcome in outcomes:
        if outcome.match:
            continue
        item: RouterMismatch = {
            "case_id": outcome.case_id,
            "expected": outcome.expected,
            "actual": outcome.actual,
            "query_prefix": outcome.query_prefix,
        }
        mismatches.append(item)
    by_expected: dict[str, dict[str, int]] = {
        c.value: {"total": 0, "correct": 0} for c in QueryClass
    }
    for row in outcomes:
        bucket = by_expected[row.expected]
        bucket["total"] += 1
        if row.match:
            bucket["correct"] += 1
    return RouterAggregate(
        labeled=total,
        correct=correct,
        accuracy=round(correct / total, 4) if total else 0.0,
        by_expected=by_expected,
        mismatches=mismatches,
    )


@dataclass
class RouterEvalReport:
    run_id: str
    golden_version: str
    git_commit: str
    backend_url: str
    metrics: RouterAggregate = field(default_factory=empty_router_aggregate)
    outcomes: list[RouterOutcome] = field(default_factory=list)
    failures: list[dict[str, str]] = field(default_factory=list)
