from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from ragger_bench.cli import main


def report() -> dict[str, Any]:
    return {
        "run_id": "synthetic",
        "golden_version": "golden-smoke-1pct",
        "case_count": 1,
        "evaluated_count": 1,
        "skipped_abstain": 0,
        "config": {"top_k": 30},
        "metrics": {stage: {"hit@1": 1.0, "recall@1": 1.0} for stage in ["bm25", "knn", "rrf"]},
        "per_case": [
            {
                "case_id": "smoke-case",
                "stages": {
                    stage: {"hit_at": {"1": True}, "recall_at": {"1": 1.0}}
                    for stage in ["bm25", "knn", "rrf"]
                },
            }
        ],
    }


def run_compare(
    tmp_path: Path, baseline: dict[str, Any], current: dict[str, Any], *args: str
) -> int:
    before, after = tmp_path / "baseline.json", tmp_path / "current.json"
    before.write_text(json.dumps(baseline))
    after.write_text(json.dumps(current))
    return main(["compare", str(before), str(after), *args])


def test_compare_equal_and_regressed_smoke(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    baseline = report()
    assert run_compare(tmp_path, baseline, copy.deepcopy(baseline)) == 0
    assert "PASS" in capsys.readouterr().out
    current = copy.deepcopy(baseline)
    current["metrics"]["rrf"]["hit@1"] = 0.0
    current["per_case"][0]["stages"]["rrf"]["hit_at"]["1"] = False
    assert run_compare(tmp_path, baseline, current) == 1
    out = capsys.readouterr().out
    assert "REGRESSION" in out and "rrf" in out and "hit@1" in out
    assert "-1.0000" in out and "smoke-case" in out


def test_tolerance_boundary_and_improvement(tmp_path: Path) -> None:
    baseline = report()
    current = report()
    baseline["metrics"]["rrf"]["recall@1"] = 0.75
    current["metrics"]["rrf"]["recall@1"] = 0.5
    assert run_compare(tmp_path, baseline, current, "--tolerance", "0.25") == 0
    assert run_compare(tmp_path, baseline, current, "--tolerance", "0.24") == 1
    assert run_compare(tmp_path, current, baseline) == 0


@pytest.mark.parametrize("missing", ["stage", "metric"])
def test_missing_stage_or_metric_is_regression(tmp_path: Path, missing: str) -> None:
    baseline = report()
    current = report()
    if missing == "stage":
        del current["metrics"]["knn"]
        del current["per_case"][0]["stages"]["knn"]
    else:
        del current["metrics"]["knn"]["recall@1"]
    assert run_compare(tmp_path, baseline, current) == 1


@pytest.mark.parametrize("bad", ["version", "case", "count", "top_k", "nan", "empty"])
def test_incomparable_or_invalid_reports_fail_closed(
    tmp_path: Path, bad: str, capsys: pytest.CaptureFixture[str]
) -> None:
    current = report()
    if bad == "version":
        current["golden_version"] = "golden-v1"
    if bad == "case":
        current["per_case"][0]["case_id"] = "other"
    if bad == "count":
        current["evaluated_count"] = 0
    if bad == "top_k":
        current["config"]["top_k"] = 5
    if bad == "nan":
        current["metrics"]["rrf"]["hit@1"] = float("nan")
    if bad == "empty":
        current["metrics"] = {}
    current["private"] = "synthetic-secret-do-not-echo"
    assert run_compare(tmp_path, report(), current) == 2
    output = capsys.readouterr()
    assert "synthetic-secret-do-not-echo" not in output.out + output.err


@pytest.mark.parametrize("tolerance", ["nan", "inf", "-0.1", "1.1"])
def test_invalid_tolerance_fails_closed(tmp_path: Path, tolerance: str) -> None:
    assert run_compare(tmp_path, report(), report(), "--tolerance", tolerance) == 2


def test_missing_or_malformed_file_is_safe(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("synthetic-private-body")
    assert main(["compare", str(bad), str(bad)]) == 2
    bad.unlink()
    assert main(["compare", str(bad), str(bad)]) == 2
    output = capsys.readouterr()
    assert "synthetic-private-body" not in output.err + output.out
