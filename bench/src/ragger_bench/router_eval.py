"""RT-03: router accuracy on labelled questions (offline; no network, no paid calls).

The evaluator only compares labels. Predictions come from a separate, owner-run probe of
the real router (paid Gemini Decisions `choice` calls); agents never run it."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, model_validator

from ragger_bench.models import SLUG, QueryClass, Strict

CLASSES = [c.value for c in QueryClass]


class RouterCase(Strict):
    id: str = Field(pattern=SLUG)
    query: str = Field(min_length=3, max_length=500)
    query_class: QueryClass


class RouterSet(Strict):
    version: str
    status: str = "draft"
    review_status: str = "pending"
    cases: list[RouterCase] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique(self) -> RouterSet:
        ids = [c.id for c in self.cases]
        if len(set(ids)) != len(ids):
            raise ValueError("duplikaty id przypadków")
        return self


def load_router_set(path: Path) -> RouterSet:
    return RouterSet.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def load_predictions(path: Path) -> dict[str, str]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in raw.items()
    ):
        raise ValueError("predykcje: oczekiwano obiektu {id_przypadku: klasa}")
    bad = sorted({v for v in raw.values() if v not in CLASSES})
    if bad:
        raise ValueError(f"predykcje: nieznane klasy {bad}")
    return raw


def evaluate(router_set: RouterSet, predictions: dict[str, str]) -> dict[str, Any]:
    ids = {c.id for c in router_set.cases}
    unknown = sorted(set(predictions) - ids)
    if unknown:
        raise ValueError(f"predykcje dla nieznanych przypadków: {unknown}")
    confusion = {actual: Counter[str]() for actual in CLASSES}
    correct = 0
    unanswered: list[str] = []
    errors: list[dict[str, str]] = []
    for case in router_set.cases:
        actual = case.query_class.value
        predicted = predictions.get(case.id)
        if predicted is None:
            unanswered.append(case.id)
            confusion[actual]["(brak)"] += 1
            continue
        confusion[actual][predicted] += 1
        if predicted == actual:
            correct += 1
        else:
            errors.append({"id": case.id, "expected": actual, "predicted": predicted})
    per_class: dict[str, dict[str, float | int]] = {}
    for label in CLASSES:
        tp = confusion[label][label]
        support = sum(confusion[label].values())
        predicted_total = sum(confusion[a][label] for a in CLASSES)
        precision = tp / predicted_total if predicted_total else 0.0
        recall = tp / support if support else 0.0
        f1 = 2 * precision * recall / (precision + recall) if tp else 0.0
        per_class[label] = {
            "support": support,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }
    total = len(router_set.cases)
    return {
        "version": router_set.version,
        "review_status": router_set.review_status,
        "cases": total,
        "accuracy": round(correct / total, 4),
        "unanswered": unanswered,
        "per_class": per_class,
        "confusion": {a: dict(c) for a, c in confusion.items()},
        "errors": errors,
    }


def render(report: dict[str, Any]) -> str:
    per_class = report["per_class"]
    lines = [
        f"Router {report['version']} ({report['review_status']}): "
        f"accuracy {report['accuracy']:.1%} na {report['cases']} przypadkach",
        "",
        "klasa      support  precision  recall  f1",
    ]
    for label in CLASSES:
        m = per_class[label]
        lines.append(
            f"{label:<10} {m['support']:>7}  {m['precision']:>9.2f}  "
            f"{m['recall']:>6.2f}  {m['f1']:.2f}"
        )
    errors = report["errors"]
    for e in errors:
        lines.append(f"✗ {e['id']}: oczekiwano {e['expected']}, jest {e['predicted']}")
    unanswered = report["unanswered"]
    if unanswered:
        lines.append(f"brak predykcji: {', '.join(unanswered)}")
    return "\n".join(lines)
