"""Compare bench run JSON reports against baseline (QA-08, D-38)."""

from __future__ import annotations

import datetime as dt
import json
import subprocess
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from .search import STAGES_WITH_LIST_METRICS
from .store import Paths, atomic_write, load_yaml

VerdictLabel = Literal["better", "same", "worse"]


class Verdict(StrEnum):
    BETTER = "better"
    SAME = "same"
    WORSE = "worse"


VERDICT_RANK = {Verdict.WORSE: 2, Verdict.SAME: 1, Verdict.BETTER: 0}


@dataclass(frozen=True, slots=True)
class MetricDelta:
    stage: str
    metric: str
    baseline: float | None
    current: float | None
    delta: float | None
    tolerance: float
    verdict: Verdict


@dataclass(frozen=True, slots=True)
class CaseRegression:
    case_id: str
    stage: str


@dataclass
class CompareResult:
    baseline_run_id: str
    current_run_id: str
    golden_version: str
    stage_verdicts: dict[str, Verdict] = field(default_factory=dict)
    metric_deltas: list[MetricDelta] = field(default_factory=list)
    case_regressions: list[CaseRegression] = field(default_factory=list)
    overall_verdict: Verdict = Verdict.SAME
    regression: bool = False
    regression_reasons: list[str] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return {
            "baseline_run_id": self.baseline_run_id,
            "current_run_id": self.current_run_id,
            "golden_version": self.golden_version,
            "overall_verdict": self.overall_verdict.value,
            "regression": self.regression,
            "regression_reasons": self.regression_reasons,
            "stage_verdicts": {k: v.value for k, v in self.stage_verdicts.items()},
            "metrics": [
                {
                    "stage": m.stage,
                    "metric": m.metric,
                    "baseline": m.baseline,
                    "current": m.current,
                    "delta": m.delta,
                    "tolerance": m.tolerance,
                    "verdict": m.verdict.value,
                }
                for m in self.metric_deltas
            ],
            "case_regressions": [
                {"case_id": r.case_id, "stage": r.stage} for r in self.case_regressions
            ],
            "case_regression_count": len(self.case_regressions),
        }


def _norm_key(key: object) -> int | str:
    if isinstance(key, int):
        return key
    text = str(key)
    if text.isdigit():
        return int(text)
    return text


def load_run_report(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: oczekiwano obiektu JSON")
    if "metrics" not in data:
        raise ValueError(f"{path}: brak pola 'metrics' — to raport z `ragger-bench run`?")
    return data


def baseline_path(paths: Paths, spec: str) -> Path:
    if spec in ("main", "default"):
        return paths.root / "baseline" / "report.json"
    path = Path(spec)
    if not path.is_absolute():
        path = paths.root / path
    return path


def try_git_baseline(paths: Paths, ref: str = "origin/main") -> dict[str, Any] | None:
    repo = paths.root.parent
    git_path = "bench/baseline/report.json"
    try:
        raw = subprocess.check_output(
            ["git", "show", f"{ref}:{git_path}"],
            cwd=repo,
            stderr=subprocess.DEVNULL,
            text=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    data = json.loads(raw)
    return data if isinstance(data, dict) else None


def load_tolerances(paths: Paths) -> dict[str, Any]:
    path = paths.root / "baseline" / "tolerances.yaml"
    if not path.is_file():
        return {
            "default": 0.02,
            "metrics": {},
            "latency_ms": {"total_p95_ms": 75},
            "case_regression_threshold": 3,
        }
    data = load_yaml(path)
    return data if isinstance(data, dict) else {}


def _metric_tolerance(cfg: dict[str, Any], metric: str) -> float:
    metrics = cfg.get("metrics") or {}
    if isinstance(metrics, dict) and metric in metrics:
        return float(metrics[metric])
    return float(cfg.get("default", 0.02))


def _latency_tolerance(cfg: dict[str, Any], key: str) -> float:
    lat = cfg.get("latency_ms") or {}
    if isinstance(lat, dict) and key in lat:
        return float(lat[key])
    return float(cfg.get("default_latency_ms", 50))


def _verdict_higher_better(
    baseline: float, current: float, tolerance: float
) -> tuple[float, Verdict]:
    delta = current - baseline
    if current < baseline - tolerance:
        return delta, Verdict.WORSE
    if current > baseline + tolerance:
        return delta, Verdict.BETTER
    return delta, Verdict.SAME


def _verdict_lower_better(
    baseline: float, current: float, tolerance: float
) -> tuple[float, Verdict]:
    delta = current - baseline
    if current > baseline + tolerance:
        return delta, Verdict.WORSE
    if current < baseline - tolerance:
        return delta, Verdict.BETTER
    return delta, Verdict.SAME


def _combine_verdicts(items: list[Verdict]) -> Verdict:
    if not items:
        return Verdict.SAME
    return max(items, key=lambda v: VERDICT_RANK[v])


def case_good_at_stage(stage_block: dict[str, Any], stage: str) -> bool:
    hit_at = stage_block.get("hit_at") or {}
    normalized = {_norm_key(k): bool(v) for k, v in hit_at.items()}
    primary = 5 if stage == "context" else 10
    if primary in normalized:
        return normalized[primary]
    recall = stage_block.get("recall_at") or {}
    rnorm = {_norm_key(k): float(v) for k, v in recall.items()}
    for cutoff in (30, 10, 5, 1):
        if cutoff in rnorm:
            return rnorm[cutoff] >= 1.0 - 1e-9
    return False


def _per_case_index(report: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in report.get("per_case") or []:
        if not isinstance(row, dict):
            continue
        cid = row.get("case_id")
        if cid:
            out[str(cid)] = row
    return out


def _case_regressions(
    baseline: dict[str, Any], current: dict[str, Any]
) -> list[CaseRegression]:
    b_idx = _per_case_index(baseline)
    c_idx = _per_case_index(current)
    regressions: list[CaseRegression] = []
    for case_id in sorted(set(b_idx) & set(c_idx)):
        b_stages = b_idx[case_id].get("stages") or {}
        c_stages = c_idx[case_id].get("stages") or {}
        for stage in STAGES_WITH_LIST_METRICS:
            key = stage.value
            if key not in b_stages or key not in c_stages:
                continue
            if case_good_at_stage(b_stages[key], key) and not case_good_at_stage(
                c_stages[key], key
            ):
                regressions.append(CaseRegression(case_id, key))
    return regressions


def compare_reports(
    baseline: dict[str, Any],
    current: dict[str, Any],
    *,
    tol_cfg: dict[str, Any] | None = None,
) -> CompareResult:
    cfg = tol_cfg or {}
    threshold = int(cfg.get("case_regression_threshold", 3))
    metric_deltas: list[MetricDelta] = []
    stage_verdicts: dict[str, Verdict] = {}

    b_metrics = baseline.get("metrics") or {}
    c_metrics = current.get("metrics") or {}
    for stage in STAGES_WITH_LIST_METRICS:
        key = stage.value
        b_block = b_metrics.get(key) or {}
        c_block = c_metrics.get(key) or {}
        if not isinstance(b_block, dict):
            b_block = {}
        if not isinstance(c_block, dict):
            c_block = {}
        keys = sorted(set(b_block) | set(c_block))
        stage_parts: list[Verdict] = []
        for metric in keys:
            if metric not in b_block or metric not in c_block:
                continue
            try:
                b_val = float(b_block[metric])
                c_val = float(c_block[metric])
            except (TypeError, ValueError):
                continue
            tol = _metric_tolerance(cfg, metric)
            delta, verdict = _verdict_higher_better(b_val, c_val, tol)
            metric_deltas.append(MetricDelta(key, metric, b_val, c_val, delta, tol, verdict))
            stage_parts.append(verdict)
        stage_verdicts[key] = _combine_verdicts(stage_parts)

    # Latencja (opcjonalnie w raporcie)
    b_lat = baseline.get("latency") or {}
    c_lat = current.get("latency") or {}
    if isinstance(b_lat, dict) and isinstance(c_lat, dict):
        lat_verdicts: list[Verdict] = []
        for lat_key in ("total_p50_ms", "total_p95_ms"):
            if lat_key not in b_lat or lat_key not in c_lat:
                continue
            b_val = float(b_lat[lat_key])
            c_val = float(c_lat[lat_key])
            tol = _latency_tolerance(cfg, lat_key)
            delta, verdict = _verdict_lower_better(b_val, c_val, tol)
            metric_deltas.append(
                MetricDelta("latency", lat_key, b_val, c_val, delta, tol, verdict)
            )
            lat_verdicts.append(verdict)
        if lat_verdicts:
            stage_verdicts["latency"] = _combine_verdicts(lat_verdicts)

    case_regs = _case_regressions(baseline, current)
    reasons: list[str] = []
    worse_metrics = [m for m in metric_deltas if m.verdict == Verdict.WORSE]
    if worse_metrics:
        sample = ", ".join(f"{m.stage}/{m.metric}" for m in worse_metrics[:5])
        extra = f" (+{len(worse_metrics) - 5})" if len(worse_metrics) > 5 else ""
        reasons.append(f"metryka poniżej tolerancji: {sample}{extra}")
    if len(case_regs) >= threshold:
        reasons.append(
            f"≥{threshold} case'y dobrze→źle ({len(case_regs)}): regresja niezależnie od średniej (D-38)"
        )

    regression = bool(reasons)
    if regression:
        overall = Verdict.WORSE
    elif any(v == Verdict.BETTER for v in stage_verdicts.values()) and not any(
        v == Verdict.WORSE for v in stage_verdicts.values()
    ):
        overall = Verdict.BETTER
    else:
        overall = Verdict.SAME

    return CompareResult(
        baseline_run_id=str(baseline.get("run_id", "—")),
        current_run_id=str(current.get("run_id", "—")),
        golden_version=str(current.get("golden_version") or baseline.get("golden_version", "—")),
        stage_verdicts=stage_verdicts,
        metric_deltas=metric_deltas,
        case_regressions=case_regs,
        overall_verdict=overall,
        regression=regression,
        regression_reasons=reasons,
    )


def render_compare_markdown(result: CompareResult) -> str:
    lines = [
        f"# Werdykt bench: `{result.current_run_id}` vs baseline `{result.baseline_run_id}`",
        "",
        f"- Golden: **{result.golden_version}**",
        f"- Werdykt ogólny: **{result.overall_verdict.value.upper()}**"
        + (" (REGRESJA)" if result.regression else ""),
        "",
    ]
    if result.regression_reasons:
        lines.append("## Powody regresji")
        lines.append("")
        for reason in result.regression_reasons:
            lines.append(f"- {reason}")
        lines.append("")

    lines.extend(["## Werdykt per etap", "", "| Etap | Werdykt |", "|---|---|"])
    order = [s.value for s in STAGES_WITH_LIST_METRICS]
    if "latency" in result.stage_verdicts:
        order.append("latency")
    for key in order:
        if key not in result.stage_verdicts:
            continue
        lines.append(f"| {key.upper()} | {result.stage_verdicts[key].value} |")

    lines.extend(["", "## Metryki (różnica vs baseline)", ""])
    lines.append("| Etap | Metryka | Baseline | Bieżący | Δ | Tolerancja | Werdykt |")
    lines.append("|---|---|---:|---:|---:|---:|---|")
    for m in result.metric_deltas:
        b = "—" if m.baseline is None else f"{m.baseline:.4f}"
        c = "—" if m.current is None else f"{m.current:.4f}"
        d = "—" if m.delta is None else f"{m.delta:+.4f}"
        lines.append(
            f"| {m.stage.upper()} | {m.metric} | {b} | {c} | {d} | {m.tolerance:.4f} | "
            f"{m.verdict.value} |"
        )

    if result.case_regressions:
        lines.extend(["", "## Case'y dobrze → źle", ""])
        by_case: dict[str, list[str]] = {}
        for row in result.case_regressions:
            by_case.setdefault(row.case_id, []).append(row.stage)
        for case_id in sorted(by_case):
            stages = ", ".join(sorted(by_case[case_id]))
            lines.append(f"- `{case_id}` ({stages})")
    lines.append("")
    return "\n".join(lines)


def write_compare_report(
    result: CompareResult,
    reports_dir: Path,
    *,
    run_id: str | None = None,
) -> tuple[Path, Path]:
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = run_id or dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    base = reports_dir / f"compare-{stamp}"
    json_path = base.with_suffix(".json")
    md_path = base.with_suffix(".md")
    payload = {
        "generated_at": dt.datetime.now(dt.UTC).isoformat(),
        **result.to_json(),
    }
    atomic_write(json_path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    atomic_write(md_path, render_compare_markdown(result))
    return md_path, json_path


def resolve_baseline_report(
    paths: Paths, spec: str, *, try_git: bool = True
) -> tuple[dict[str, Any], str]:
    """Ładuje baseline; zwraca (raport, opis źródła)."""
    if spec.startswith("git:"):
        ref = spec.split(":", 1)[1] or "origin/main"
        data = try_git_baseline(paths, ref=ref)
        if data is None:
            raise FileNotFoundError(f"brak {ref}:bench/baseline/report.json w git")
        return data, f"git:{ref}"
    path = baseline_path(paths, spec)
    if path.is_file():
        return load_run_report(path), str(path)
    if try_git and spec in ("main", "default"):
        data = try_git_baseline(paths)
        if data is not None:
            return data, "git:origin/main"
    raise FileNotFoundError(f"brak baseline: {path} (i brak w git przy spec={spec!r})")