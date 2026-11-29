"""QA-08: synthetic report comparison and CI exit semantics."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ragger_bench.compare import (
    Verdict,
    case_good_at_stage,
    compare_reports,
    load_run_report,
    resolve_baseline_report,
    write_compare_report,
)
from ragger_bench.store import Paths


def _synthetic_report(
    run_id: str,
    *,
    rrf_hit10: float = 0.9,
    per_case: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "golden_version": "golden-v1",
        "metrics": {
            "bm25": {"hit@10": 0.85, "mrr": 0.5},
            "knn": {"hit@10": 0.84, "mrr": 0.49},
            "rrf": {"hit@10": rrf_hit10, "mrr": 0.6, "ndcg@10": 0.55},
            "drex": {"recall@30": 0.88},
            "rerank": {"hit@10": 0.82, "mrr": 0.58},
            "context": {"hit@5": 0.8},
        },
        "latency": {"total_p50_ms": 120.0, "total_p95_ms": 200.0},
        "per_case": per_case or [],
    }


def _case_row(case_id: str, *, rrf_hit10: bool, bm25_hit10: bool = True) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "stages": {
            "bm25": {"hit_at": {10: bm25_hit10}},
            "knn": {"hit_at": {10: True}},
            "rrf": {"hit_at": {10: rrf_hit10}},
            "drex": {"recall_at": {"30": 1.0 if rrf_hit10 else 0.0}},
            "rerank": {"hit_at": {10: rrf_hit10}},
            "context": {"hit_at": {5: rrf_hit10}},
        },
    }


def test_case_good_at_stage_hit_and_recall() -> None:
    assert case_good_at_stage({"hit_at": {10: True}}, "rrf") is True
    assert case_good_at_stage({"hit_at": {10: False}}, "rrf") is False
    assert case_good_at_stage({"hit_at": {5: True}}, "context") is True
    assert case_good_at_stage({"recall_at": {"30": 1.0}}, "drex") is True
    assert case_good_at_stage({"recall_at": {"30": 0.5}}, "drex") is False


def test_compare_metric_within_tolerance_is_same() -> None:
    base = _synthetic_report("baseline", rrf_hit10=0.90)
    cur = _synthetic_report("current", rrf_hit10=0.895)
    result = compare_reports(base, cur, tol_cfg={"default": 0.02, "case_regression_threshold": 3})
    rrf_delta = next(m for m in result.metric_deltas if m.stage == "rrf" and m.metric == "hit@10")
    assert rrf_delta.verdict == Verdict.SAME
    assert result.overall_verdict == Verdict.SAME
    assert not result.regression


def test_compare_metric_below_tolerance_is_worse() -> None:
    base = _synthetic_report("baseline", rrf_hit10=0.90)
    cur = _synthetic_report("current", rrf_hit10=0.85)
    result = compare_reports(base, cur, tol_cfg={"default": 0.02, "case_regression_threshold": 3})
    assert result.regression
    assert result.overall_verdict == Verdict.WORSE
    assert any("metryka poniżej tolerancji" in r for r in result.regression_reasons)


def test_compare_three_case_regressions_triggers_d38() -> None:
    base = _synthetic_report(
        "baseline",
        per_case=[
            _case_row("a", rrf_hit10=True),
            _case_row("b", rrf_hit10=True),
            _case_row("c", rrf_hit10=True),
            _case_row("d", rrf_hit10=True),
        ],
    )
    cur = _synthetic_report(
        "current",
        per_case=[
            _case_row("a", rrf_hit10=False),
            _case_row("b", rrf_hit10=False),
            _case_row("c", rrf_hit10=False),
            _case_row("d", rrf_hit10=True),
        ],
    )
    result = compare_reports(base, cur, tol_cfg={"default": 0.02, "case_regression_threshold": 3})
    assert len(result.case_regressions) >= 3
    assert result.regression
    assert any("D-38" in r for r in result.regression_reasons)


def test_compare_writes_md_and_json(tmp_path: Path) -> None:
    base = _synthetic_report("b1")
    cur = _synthetic_report("c1")
    result = compare_reports(base, cur, tol_cfg={"default": 0.02, "case_regression_threshold": 3})
    reports = tmp_path / "reports"
    md, js = write_compare_report(result, reports, run_id="test")
    assert md.is_file() and js.is_file()
    payload = json.loads(js.read_text(encoding="utf-8"))
    assert payload["overall_verdict"] == result.overall_verdict.value


def test_resolve_baseline_local_file(tmp_path: Path) -> None:
    root = tmp_path / "bench"
    baseline_dir = root / "baseline"
    baseline_dir.mkdir(parents=True)
    report = _synthetic_report("base")
    path = baseline_dir / "report.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    paths = Paths(root)
    loaded, source = resolve_baseline_report(paths, "main", try_git=False)
    assert loaded["run_id"] == "base"
    assert "report.json" in source


def test_load_run_report_requires_metrics(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="metrics"):
        load_run_report(bad)
