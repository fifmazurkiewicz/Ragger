"""Read golden-smoke-1pct JSON reports from bench/reports (live, bez rebuildu UI)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

GOLDEN_SMOKE_VERSION = "golden-smoke-1pct"


def load_smoke_reports(reports_dir: Path) -> list[dict[str, Any]]:
    """List smoke JSON reports, najnowszy run_id pierwszy."""
    if not reports_dir.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for path in sorted(reports_dir.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(raw, dict):
            continue
        if raw.get("golden_version") != GOLDEN_SMOKE_VERSION:
            continue
        if not isinstance(raw.get("run_id"), str):
            continue
        out.append(raw)
    out.sort(key=lambda item: str(item["run_id"]), reverse=True)
    return out
