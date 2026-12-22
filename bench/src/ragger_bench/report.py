"""Bench run report (markdown + JSON) for bench/reports/."""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .metrics import (
    HIT_CUTOFFS,
    NDCG_CUTOFF,
    RECALL_CUTOFFS,
    CaseStageMetrics,
    aggregate_hit_rates,
    aggregate_mean,
    aggregate_recall,
)
from .router_metrics import RouterAggregate, empty_router_aggregate
from .search import StageName
from .store import atomic_write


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
    latency_ms: dict[str, float] = field(default_factory=dict)
    failures: list[dict[str, object]] = field(default_factory=list)
    per_case: list[dict[str, Any]] = field(default_factory=list)
    router: RouterAggregate = field(default_factory=empty_router_aggregate)

    def finalize(self, rows: dict[StageName, list[CaseStageMetrics]]) -> None:
        self.metrics = {}
        core = {StageName.BM25, StageName.KNN, StageName.RRF}
        for stage in StageName:
            stage_rows = rows.get(stage, [])
            if stage not in core and not stage_rows:
                continue
            self.metrics[stage.value] = {
                **{f"hit@{k}": round(aggregate_hit_rates(stage_rows, k), 4) for k in HIT_CUTOFFS},
                **{
                    f"recall@{k}": round(aggregate_recall(stage_rows, k), 4) for k in RECALL_CUTOFFS
                },
                "mrr": round(aggregate_mean(stage_rows, "mrr"), 4),
                f"ndcg@{NDCG_CUTOFF}": round(aggregate_mean(stage_rows, "ndcg_at_10"), 4),
            }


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
        "latency_ms": report.latency_ms,
        "failures": report.failures,
        "per_case": report.per_case,
        "router": report.router,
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
        "## Metryki deterministyczne (QA-07)",
        "",
        "| Etap | "
        + " | ".join(f"hit@{k}" for k in HIT_CUTOFFS)
        + " | "
        + " | ".join(f"recall@{k}" for k in RECALL_CUTOFFS)
        + f" | MRR | nDCG@{NDCG_CUTOFF} |",
        "|" + "|".join(["---"] * (1 + len(HIT_CUTOFFS) + len(RECALL_CUTOFFS) + 2)) + "|",
    ]
    for stage in StageName:
        if stage.value not in report.metrics:
            continue
        m = report.metrics[stage.value]
        row = [stage.value.upper()]
        row += [f"{m.get(f'hit@{k}', 0):.2%}" for k in HIT_CUTOFFS]
        row += [f"{m.get(f'recall@{k}', 0):.2%}" for k in RECALL_CUTOFFS]
        row += [f"{m.get('mrr', 0):.4f}", f"{m.get(f'ndcg@{NDCG_CUTOFF}', 0):.4f}"]
        lines.append("| " + " | ".join(row) + " |")
    if report.latency_ms:
        lines.extend(["", "### Latencja (średnia z ocenionych case'ów)", ""])
        for key in sorted(report.latency_ms):
            lines.append(f"- `{key}`: {report.latency_ms[key]:.1f} ms")
    if report.router["labeled"]:
        router = report.router
        lines.extend(
            [
                "",
                "## Router (RT-03)",
                "",
                f"- Trafność `query_class`: **{router['correct']}/{router['labeled']}** "
                f"({router['accuracy']:.1%})",
                "",
            ]
        )
        if router["mismatches"]:
            lines.append("### Niedopasowania")
            lines.append("")
            for mismatch in router["mismatches"]:
                lines.append(
                    f"- `{mismatch['case_id']}`: oczekiwano **{mismatch['expected']}**, "
                    f"otrzymano **{mismatch['actual']}**"
                )
            lines.append("")
    if report.per_case:
        lines.extend(["", "## Ślad dowodu (QA-06)", ""])
        for case_row in report.per_case:
            cid = case_row.get("case_id", "—")
            trail = case_row.get("evidence_trail") or {}
            parts = [f"**`{cid}`**"]
            for stage_key, fields in sorted(trail.items()):
                if not isinstance(fields, dict):
                    continue
                hits = ", ".join(
                    f"hit_{k}={'✓' if fields.get(f'hit_{k}') else '×'}" for k in HIT_CUTOFFS
                )
                rank = fields.get("rank")
                extra = ""
                if stage_key == "gemini_decisions" and "p_decision" in fields:
                    p = fields.get("p_decision")
                    extra = f", p_decision={p if p is not None else '—'}"
                parts.append(
                    f"{stage_key}: {hits}, rank={rank if rank is not None else '—'}{extra}"
                )
            lines.append("- " + "; ".join(parts))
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
