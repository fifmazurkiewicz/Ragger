"""G1 TOiPA: run ten independent text turns on the local, indexed SimplyBot corpus.

From the repo root, with SIMPLYBOT_API_KEY or RAGGER_API_KEY in the environment:
    uv run --project backend python scripts/toipa_g1_answer_smoke.py > matrix.json

G3 voice turn (F3 budget, short spoken answer), optionally against another backend:
    uv run --project backend python scripts/toipa_g1_answer_smoke.py \
        --style voice --base-url http://127.0.0.1:8001 > voice.json

Stdout is the JSON matrix. Exit 0 means all ten SSE exchanges completed.
Compare answer_text and sources with expected_direction to assess answer quality.
"""

import argparse
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic

import httpx

SCENARIOS = Path(__file__).resolve().parents[1] / "docs/eval/toipa-g1-scenarios.md"


def load_cases() -> list[tuple[int, str, str]]:
    rows = re.findall(
        r"^\|\s*(\d+)\s*\|[^|\n]+\| *([^|\n]+?) *\| *(answer|clarify|abstain) *\|$",
        SCENARIOS.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    cases = [(int(case_id), question, expected) for case_id, question, expected in rows]
    if [case_id for case_id, _, _ in cases] != list(range(1, 11)):
        raise ValueError("expected scenario IDs 1 through 10 in the G1 table")
    return cases


def ask(client: httpx.Client, question: str, style: str = "text") -> dict:
    response = client.post(
        "/v1/answer",
        json={
            "query": question,
            "scope": {"group_ids": ["simplybot"]},
            "style": style,
        },
    )
    response.raise_for_status()
    if response.headers.get("content-type", "").split(";")[0] != "text/event-stream":
        raise ValueError("expected an SSE response")

    # Ragger emits one JSON data line per frame with stream_tokens disabled.
    frames = []
    for block in response.text.replace("\r\n", "\n").strip().split("\n\n"):
        event, data = block.split("\n", 1)
        if not event.startswith("event: ") or not data.startswith("data: "):
            raise ValueError("invalid SSE frame")
        frames.append((event[7:], json.loads(data[6:])))
    if [name for name, _ in frames] != ["fragments", "answer", "done"]:
        raise ValueError("incomplete or unexpected SSE sequence")
    fragments, answer, done = (payload for _, payload in frames)
    if not done["trace_id"] or done["trace_id"] != fragments["trace_id"]:
        raise ValueError("inconsistent trace_id")
    return {
        "http_status": response.status_code,
        "trace_id": done["trace_id"],
        "retrieved_count": len(fragments["results"]),
        "retrieval_degraded": fragments["degraded"],
        "answer_text": answer["text"],
        "abstain": answer["abstain"],
        "sources": [
            {k: source[k] for k in ("citation", "doc_id", "chunk_id", "page")}
            for source in answer["sources"]
        ],
        "answer_degraded": answer["degraded"],
        "answer_timings_ms": answer.get("timings_ms", {}),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--style", choices=["text", "voice"], default="text")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    key = os.environ.get("SIMPLYBOT_API_KEY") or os.environ.get("RAGGER_API_KEY")
    if not key:
        print("Set SIMPLYBOT_API_KEY or RAGGER_API_KEY locally.", file=sys.stderr)
        return 2
    cases = load_cases()
    started = datetime.now(UTC).isoformat()
    rows = []
    with httpx.Client(
        base_url=args.base_url,
        headers={"Authorization": f"Bearer {key}", "Accept": "text/event-stream"},
        trust_env=False,
        timeout=120,
    ) as client:
        for case_id, question, expected in cases:
            row = {"id": case_id, "question": question, "expected_direction": expected}
            before = monotonic()
            try:
                row.update(ask(client, question, args.style))
            except httpx.HTTPStatusError as exc:
                row.update(error="http_status", http_status=exc.response.status_code)
            except (httpx.RequestError, ValueError, KeyError, TypeError) as exc:
                row["error"] = type(exc).__name__
            row["elapsed_ms"] = round((monotonic() - before) * 1000)
            rows.append(row)
            print(f"G1 {case_id}/10: {row.get('error', 'ok')}", file=sys.stderr)
    matrix = {
        "started_at": started,
        "group": "simplybot",
        "style": args.style,
        "results": rows,
    }
    print(json.dumps(matrix, ensure_ascii=False, indent=2))
    return int(any("error" in row for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
