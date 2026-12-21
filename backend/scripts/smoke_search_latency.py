#!/usr/bin/env python3
"""Smoke p50/p95 for /v1/search timings (Faza I). Caps request count."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parents[2]


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return float("nan")
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    k = (len(sorted_vals) - 1) * p
    f = int(k)
    c = min(f + 1, len(sorted_vals) - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--backend",
        default=os.environ.get("SMOKE_BACKEND_URL", "http://127.0.0.1:8000"),
    )
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--label", default="run")
    parser.add_argument(
        "--golden",
        default=str(ROOT / "bench/golden/golden-v1.yaml"),
    )
    args = parser.parse_args()
    key = os.environ.get("RAGGER_API_KEY", "").strip()
    if not key:
        print("RAGGER_API_KEY missing", file=sys.stderr)
        return 2
    cases = yaml.safe_load(Path(args.golden).read_text(encoding="utf-8"))["cases"]
    queries = [c["query"] for c in cases if isinstance(c.get("query"), str)][
        : args.limit
    ]
    totals: list[float] = []
    stages: dict[str, list[float]] = {
        "bm25_knn": [],
        "gemini_decisions": [],
        "rerank": [],
        "total": [],
    }
    errors = 0
    with httpx.Client(timeout=120.0) as client:
        health = client.get(f"{args.backend.rstrip('/')}/health")
        health.raise_for_status()
        for i, query in enumerate(queries, 1):
            response = client.post(
                f"{args.backend.rstrip('/')}/v1/search",
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json={"query": query, "top_k": 5},
            )
            if response.status_code != 200:
                errors += 1
                print(f"#{i} HTTP {response.status_code}", file=sys.stderr)
                continue
            body = response.json()
            timings = body.get("timings_ms") or {}
            total = float(timings.get("total", float("nan")))
            totals.append(total)
            for name in stages:
                if name in timings:
                    stages[name].append(float(timings[name]))
            print(
                f"#{i} total={total:.0f}ms bm25_knn={timings.get('bm25_knn')} "
                f"decision={timings.get('gemini_decisions')} "
                f"rerank={timings.get('rerank')} "
                f"budget_exceeded={total > 2000}",
                flush=True,
            )
    totals_sorted = sorted(v for v in totals if v == v)
    summary = {
        "label": args.label,
        "backend": args.backend,
        "n": len(totals_sorted),
        "errors": errors,
        "p50_total_ms": percentile(totals_sorted, 0.5) if totals_sorted else None,
        "p95_total_ms": percentile(totals_sorted, 0.95) if totals_sorted else None,
        "stages_p50_ms": {
            k: percentile(sorted(v), 0.5) if v else None for k, v in stages.items()
        },
        "note": "cost_usd absent from /v1/search; use OpenRouter/Langfuse usage",
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if errors == 0 and totals_sorted else 1


if __name__ == "__main__":
    raise SystemExit(main())
