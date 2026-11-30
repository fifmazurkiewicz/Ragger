"""Offline QA-08 comparison of complete one-case smoke reports."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator

from .search import StageName

Score = Annotated[FiniteFloat, Field(ge=0, le=1)]
Cutoff = Literal["1", "5", "10", "30"]
Metric = Annotated[str, Field(pattern=r"^(?:(?:hit|recall)@(?:1|5|10|30)|mrr|ndcg@10)$")]


class Snapshot(BaseModel):
    model_config = ConfigDict(strict=True)
    hit_at: dict[Cutoff, bool] = Field(min_length=1)
    recall_at: dict[Cutoff, Score] = Field(min_length=1)
    mrr: Score | None = None
    ndcg: Score | None = Field(default=None, alias="ndcg@10")

    def metrics(self) -> dict[str, float]:
        values = {f"hit@{k}": float(v) for k, v in self.hit_at.items()}
        values.update({f"recall@{k}": v for k, v in self.recall_at.items()})
        if self.mrr is not None:
            values["mrr"] = self.mrr
        if self.ndcg is not None:
            values["ndcg@10"] = self.ndcg
        return values


class Case(BaseModel):
    case_id: str = Field(min_length=1)
    stages: dict[StageName, Snapshot]


class Config(BaseModel):
    top_k: int = Field(ge=1)


class SmokeReport(BaseModel):
    model_config = ConfigDict(strict=True)
    golden_version: Literal["golden-smoke-1pct"]
    case_count: Literal[1]
    evaluated_count: Literal[1]
    skipped_abstain: Literal[0]
    config: Config
    metrics: dict[StageName, dict[Metric, Score]] = Field(min_length=1)
    per_case: list[Case] = Field(min_length=1, max_length=1)

    @model_validator(mode="after")
    def complete(self) -> SmokeReport:
        if set(self.metrics) != set(self.per_case[0].stages):
            raise ValueError("stage mismatch")
        if any(not values for values in self.metrics.values()):
            raise ValueError("empty metrics")
        return self


def compare_files(baseline: Path, current: Path, tolerance: float = 0) -> tuple[str, bool]:
    """Return Markdown and regression flag. Invalid inputs never become PASS."""
    try:
        before = SmokeReport.model_validate_json(baseline.read_text(encoding="utf-8"))
        after = SmokeReport.model_validate_json(current.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # Pydantic errors include raw input: never print report contents or paths.
        raise ValueError("invalid smoke report") from None
    if (
        before.config.top_k != after.config.top_k
        or before.per_case[0].case_id != after.per_case[0].case_id
    ):
        raise ValueError("incomparable smoke reports: top_k or case IDs differ")
    if not 0 <= tolerance <= 1:
        raise ValueError("tolerance must be finite and between 0 and 1")
    threshold = Decimal(str(tolerance))
    lines = [
        "# QA-08 golden-smoke-1pct",
        "",
        "| Stage | Metric | Baseline | Current | Delta |",
        "|---|---|---:|---:|---:|",
    ]
    regressed = False
    affected: set[str] = set()
    for stage in sorted(set(before.metrics) | set(after.metrics)):
        old, new = before.metrics.get(stage, {}), after.metrics.get(stage, {})
        for metric in sorted(set(old) | set(new)):
            a, b = old.get(metric), new.get(metric)
            delta = Decimal(str(b)) - Decimal(str(a)) if a is not None and b is not None else None
            lost = a is not None and (b is None or (delta is not None and delta < -threshold))
            regressed |= lost
            if lost:
                affected.add(f"{before.per_case[0].case_id} · {stage.value} · {metric}")
            lines.append(
                f"| {stage.value} | {metric} | {a if a is not None else 'new'} | {b if b is not None else 'missing'} | {f'{delta:+.4f}' if delta is not None else '—'} |"
            )
        old_case = before.per_case[0].stages.get(stage)
        new_case = after.per_case[0].stages.get(stage)
        if old_case is not None:
            new_values = new_case.metrics() if new_case else {}
            for metric, value in old_case.metrics().items():
                now = new_values.get(metric)
                if now is None or Decimal(str(now)) - Decimal(str(value)) < -threshold:
                    regressed = True
                    affected.add(f"{before.per_case[0].case_id} · {stage.value} · {metric}")
    lines.extend(["", "REGRESSION" if regressed else "PASS", ""])
    lines.extend(f"- {item}" for item in sorted(affected))
    return "\n".join(lines) + "\n", regressed
