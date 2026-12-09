#!/usr/bin/env python3
"""Phase J smoke: AG-02 search loop / AG-03 grounding, with vs without (paid, capped).

Needs RAGGER_API_KEY and a running backend (SMOKE_BACKEND_URL, default :8000; use your
own instance on another port). Default golden = the 1% smoke set. Prints per case:
evidence hit (quote found in any returned fragment), hits, latency, steps; and for
/v1/answer: sentences checked/removed. Providers bill the cost; keep --limit small.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from time import perf_counter

import httpx
import yaml

ROOT = Path(__file__).resolve().parents[2]


def norm(text: str) -> str:
    return re.sub(r"[\s|]+", " ", text).strip().casefold()


def evidence_hit(case: dict, results: list[dict]) -> bool:
    quotes = [norm(e["quote"]) for e in case.get("expected_evidence") or []]
    blob = " ".join(norm(r["text"]) for r in results)
    return bool(quotes) and all(q[:60] in blob for q in quotes)


def run_search(client, base, headers, case, agent) -> dict:
    body: dict = {"query": case["query"], "top_k": 5}
    if agent:
        body["agent"] = {"search_loop": True}
    t0 = perf_counter()
    r = client.post(f"{base}/v1/search?debug=true", headers=headers, json=body)
    ms = (perf_counter() - t0) * 1000
    data = r.json() if r.status_code == 200 else {}
    steps = (data.get("trace") or {}).get("agent_loop") or []
    return {
        "status": r.status_code,
        "hit": evidence_hit(case, data.get("results", [])),
        "n": len(data.get("results", [])),
        "ms": round(ms),
        "steps": len(steps),
    }


def run_answer(client, base, headers, case, verify) -> dict:
    body: dict = {"query": case["query"], "top_k": 5}
    if verify:
        body["agent"] = {"verify_grounding": True}
    t0 = perf_counter()
    r = client.post(f"{base}/v1/answer", headers=headers, json=body)
    ms = (perf_counter() - t0) * 1000
    answer: dict = {}
    for block in r.text.split("\n\n"):
        if block.startswith("event: answer"):
            answer = json.loads(block.split("data: ", 1)[1])
    g = answer.get("grounding") or {}
    return {
        "abstain": answer.get("abstain"),
        "ms": round(ms),
        "checked": g.get("checked"),
        "removed": len(g.get("removed") or []),
        "degraded": answer.get("degraded"),
    }


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument(
        "--backend",
        default=os.environ.get("SMOKE_BACKEND_URL", "http://127.0.0.1:8000"),
    )
    p.add_argument("--limit", type=int, default=3)
    p.add_argument(
        "--golden", default=str(ROOT / "bench/golden/golden-smoke-1pct.yaml")
    )
    p.add_argument("--answer", action="store_true", help="also compare AG-03")
    a = p.parse_args()
    key = os.environ.get("RAGGER_API_KEY", "").strip()
    if not key:
        print("RAGGER_API_KEY missing", file=sys.stderr)
        return 2
    headers = {"Authorization": f"Bearer {key}"}
    cases = yaml.safe_load(Path(a.golden).read_text(encoding="utf-8"))["cases"][
        : a.limit
    ]
    with httpx.Client(timeout=120.0) as client:
        for case in cases:
            row = {"id": case["id"][:48]}
            row["search_off"] = run_search(client, a.backend, headers, case, False)
            row["search_loop"] = run_search(client, a.backend, headers, case, True)
            if a.answer:
                row["answer_off"] = run_answer(client, a.backend, headers, case, False)
                row["answer_verify"] = run_answer(
                    client, a.backend, headers, case, True
                )
            print(json.dumps(row, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
