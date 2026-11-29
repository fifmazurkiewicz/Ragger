"""One search with the SimplyBot key against a running backend (Faza C smoke).

    RAGGER_URL=http://127.0.0.1:8000 SIMPLYBOT_API_KEY=... \
        uv run python scripts/smoke_simplybot_search.py "pytanie"

Exactly one POST /v1/search (top_k=3, no retry). Prints only hit count and
chunk/doc ids - never the key, query or document text. Exit 0 iff >=1 hit.
"""

from __future__ import annotations

import os
import sys

import httpx


def main() -> int:
    key = os.environ.get("SIMPLYBOT_API_KEY", "")
    if not key:
        print("set SIMPLYBOT_API_KEY locally", file=sys.stderr)
        return 2
    base = os.environ.get("RAGGER_URL", "http://127.0.0.1:8000")
    query = sys.argv[1] if len(sys.argv) > 1 else "opłaty za prowadzenie konta"
    r = httpx.post(
        f"{base}/v1/search",
        headers={"Authorization": f"Bearer {key}", "Accept": "application/json"},
        json={"query": query, "top_k": 3},
        timeout=30,
    )
    print(f"status={r.status_code}")
    if r.status_code != 200:
        return 1
    data = r.json()
    results = data.get("results", [])
    print(f"hits={len(results)} abstain={data.get('abstain')}")
    for hit in results:
        print(f"chunk_id={hit.get('chunk_id')} doc_id={hit.get('doc_id')}")
    return 0 if results else 1


if __name__ == "__main__":
    raise SystemExit(main())
