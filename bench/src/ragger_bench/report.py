"""Bench run report (markdown + JSON) for bench/reports/."""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .metrics import (
    HIT_CUTOFFS,
    RECALL_CUTOFFS,
    STAGE_HIT_CUTOFFS,
    CaseStageMetrics,
    CostSummary,
    LatencySummary,
    aggregate_drex_precision,
    aggregate_hit_rates,
    aggregate_mean,
    aggregate_recall,
)
from .search import STAGES_WITH_LIST_METRICS, StageName
from .store import atomic_write
from .trail import FunnelCounts


@dataclass
class RunReport:
    run_id: str
    golden_version: str
    git_commit: str
    backend_url: str
    config: dict[str, Any]
    case_count: int
    evaluated_count: int
    skipped_abstain: int
    unmapped_doc_ids: int
    metrics: dict[str, dict[str, float]] = field(default_factory=dict)
    funnel: dict[str, Any] | None = None
    latency: dict[str, Any] | None = None
    cost: dict[str, Any] | None = None
    failures: list[dict[str, object]] = field(default_factory=list)
    per_case: list[dict[str, Any]] = field(default_factory=list)

    def finalize(
        self,
        rows: dict[StageName, list[CaseStageMetrics]],
        *,
        funnel: FunnelCounts | None = None,
        latency: LatencySummary | None = None,
        cost: CostSummary | None = None,
    ) -> None:
        self.metrics = {}
        for stage in STAGES_WITH_LIST_METRICS:
            stage_rows = rows.get(stage, [])
            cutoffs = STAGE_HIT_CUTOFFS.get(stage, HIT_CUTOFFS)
            block: dict[str, float] = {
                **{f"hit@{k}": round(aggregate_hit_rates(stage_rows, k), 4) for k in cutoffs},
                **{
                    f"recall@{k}": round(aggregate_recall(stage_rows, k), 4)
                    for k in RECALL_CUTOFFS
                },
            }
            if stage in (StageName.BM25, StageName.KNN, StageName.RRF, StageName.RERANK):
                block["mrr"] = round(aggregate_mean(stage_rows, "mrr"), 4)
                block["ndcg@10"] = round(aggregate_mean(stage_rows, "ndcg_at_10"), 4)
            if stage == StageName.DREX:
                prec = aggregate_drex_precision(stage_rows)
                if prec is not None:
                    block["filter_precision"] = round(prec, 4)
            self.metrics[stage.value] = block
        self.funnel = funnel.to_json() if funnel else None
        self.latency = latency.to_json() if latency else None
        self.cost = cost.to_json() if cost else None


def write_report(report: RunReport, reports_dir: Path) -> tuple[Path, Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    base = reports_dir / report.run_id
    json_path = base.with_suffix(".json")
    md_path = base.with_suffix(".md")
    payload = {
        "run_id": report.run_id,
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        "golden_version": report.golden_version,
        "git_commit": report.git_commit,
        "backend_url": report.backend_url,
        "config": report.config,
        "case_count": report.case_count,
        "evaluated_count": report.evaluated_count,
        "skipped_abstain": report.skipped_abstain,
        "unmapped_doc_ids": report.unmapped_doc_ids,
        "metrics": report.metrics,
        "funnel": report.funnel,
        "latency": report.latency,
        "cost": report.cost,
        "failures": report.failures,
        "per_case": report.per_case,
    }
    atomic_write(json_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    atomic_write(md_path, render_markdown(report))
    return md_path, json_path


def render_markdown(report: RunReport) -> str:
    lines = [
        f"# Bench run `{report.run_id}`",
        "",
        f"- Golden: **{report.golden_version}**",
        f"- Commit: `{report.git_commit or '—'}`",
        f"- Backend: `{report.backend_url}`",
        f"- Case'y: {report.evaluated_count} ocenionych / {report.case_count} łącznie "
        f"(pominięte abstain: {report.skipped_abstain})",
        "",
        "## Konfiguracja",
        "",
        "```json",
        json.dumps(report.config, ensure_ascii=False, indent=2),
        "```",
        "",
        "## Metryki",
        "",
        "| Etap | "
        + " | ".join(f"hit@{k}" for k in HIT_CUTOFFS)
        + " | recall@30 | MRR | nDCG@10 |",
        "|" + "|".join(["---"] * 7) + "|",
    ]
    for stage in STAGES_WITH_LIST_METRICS:
        m = report.metrics.get(stage.value, {})
        cutoffs = STAGE_HIT_CUTOFFS.get(stage, HIT_CUTOFFS)
        hit_cells = []
        for k in HIT_CUTOFFS:
            if k in cutoffs:
                hit_cells.append(f"{m.get(f'hit@{k}', 0):.2%}")
            else:
                hit_cells.append("—")
        mrr = f"{m.get('mrr', 0):.3f}" if "mrr" in m else "—"
        ndcg = f"{m.get('ndcg@10', 0):.3f}" if "ndcg@10" in m else "—"
        recall30 = f"{m.get('recall@30', 0):.2%}"
        prec_note = ""
        if stage == StageName.DREX and "filter_precision" in m:
            prec_note = f" (prec. filtra {m['filter_precision']:.2%})"
        row = [stage.value.upper() + prec_note, *hit_cells, recall30, mrr, ndcg]
        lines.append("| " + " | ".join(row) + " |")

    if report.funnel:
        lines.extend(["", "## Lejek dowodu", ""])
        hits = report.funnel.get("hits_per_stage") or {}
        drops = report.funnel.get("drops_between") or {}
        lines.append("| Etap | Trafienia (dowody) | Utrata z poprzedniego |")
        lines.append("|---|---:|---:|")
        for stage in STAGES_WITH_LIST_METRICS:
            key = stage.value
            lines.append(
                f"| {key.upper()} | {hits.get(key, 0)} | {drops.get(key, 0)} |"
            )

    if report.latency:
        lines.extend(
            [
                "",
                "## Latencja",
                "",
                f"- total p50: **{report.latency.get('total_p50_ms', 0):.1f} ms**",
                f"- total p95: **{report.latency.get('total_p95_ms', 0):.1f} ms**",
            ]
        )
        per = report.latency.get("per_key") or {}
        if per:
            lines.append("")
            lines.append("| Klucz | p50 | p95 | średnia |")
            lines.append("|---|---:|---:|---:|")
            for key, stats in per.items():
                if not isinstance(stats, dict):
                    continue
                lines.append(
                    f"| `{key}` | {stats.get('p50_ms', 0)} | {stats.get('p95_ms', 0)} | "
                    f"{stats.get('mean_ms', 0)} |"
                )

    if report.cost:
        lines.extend(
            [
                "",
                "## Koszt",
                "",
                f"- Suma: **${report.cost.get('total_usd', 0):.6f}**",
            ]
        )

    if report.failures:
        lines.extend(["", "## Chybienia (brak hit@10 na RRF)", ""])
        for fail in report.failures:
            raw = fail.get("reasons", [])
            reasons_list = raw if isinstance(raw, list) else [raw]
            reasons = ", ".join(str(r) for r in reasons_list)
            lines.append(f"- `{fail.get('case_id')}`: {reasons}")
            q = fail.get("query")
            if q:
                lines.append(f"  - pytanie: {q}")
    lines.append("")
    return "\n".join(lines)