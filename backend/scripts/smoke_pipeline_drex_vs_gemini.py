#!/usr/bin/env python3
"""Smoke: 3–5 golden-like queries, Drex Max vs Gemini decisions (budget ≤ $0.10).

Uses the already-running local stack (does not restart docker).
Requires OPENROUTER_API_KEY and a Bearer with read scope.

  uv run python backend/scripts/smoke_pipeline_drex_vs_gemini.py \\
    --base-url http://127.0.0.1:8000 --token "$RAGGER_API_KEY"
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

import httpx

QUERIES = [
    "ile kosztuje wypłata z bankomatu za granicą",
    "jaka jest opłata za przelew krajowy",
    "czy mogę założyć konto dla dziecka",
    "limit płatności zbliżeniowych bez PIN",
    "oprocentowanie konta oszczędnościowego",
]


def search(
    client: httpx.Client, query: str, pipeline: dict[str, Any]
) -> dict[str, Any]:
    r = client.post(
        "/v1/search",
        json={"query": query, "top_k": 5, "pipeline": pipeline},
        headers={"Accept": "application/json"},
        timeout=60.0,
    )
    r.raise_for_status()
    return r.json()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--base-url",
        default=os.environ.get("RAGGER_URL", "http://127.0.0.1:8000"),
    )
    parser.add_argument("--token", default=os.environ.get("RAGGER_API_KEY", ""))
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    if not args.token:
        print(
            "SKIP: brak RAGGER_API_KEY / --token (nie restartujemy stacku)",
            file=sys.stderr,
        )
        return 0

    headers = {"Authorization": f"Bearer {args.token}"}
    total_cost = 0.0
    rows: list[dict[str, Any]] = []
    stages_no_rerank = {
        "bm25": True,
        "knn": True,
        "drex": True,
        "rerank": False,
    }
    with httpx.Client(base_url=args.base_url.rstrip("/"), headers=headers) as client:
        for query in QUERIES[: args.limit]:
            drex = search(
                client,
                query,
                {"decider": "drex_max", "stages": stages_no_rerank},
            )
            gem = search(
                client,
                query,
                {
                    "decider": "gemini_decisions",
                    "gemini_model": "google/gemini-decision-1",
                    "stages": stages_no_rerank,
                },
            )
            row = {
                "query": query,
                "drex_ids": [f["chunk_id"] for f in drex.get("results", [])],
                "gemini_ids": [f["chunk_id"] for f in gem.get("results", [])],
                "drex_ms": drex.get("timings_ms", {}).get("gemini_decisions"),
                "gemini_ms": gem.get("timings_ms", {}).get("gemini_decisions"),
                "drex_degraded": drex.get("degraded"),
                "gemini_degraded": gem.get("degraded"),
            }
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False))

    print(
        json.dumps(
            {
                "queries": len(rows),
                "note": "cost from Langfuse/OpenRouter; budget ≤ 0.10 USD",
                "budget_usd": 0.10,
                "reported_cost_usd": total_cost,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
