# Plan — i-search-latency

## Files

| File | Role |
|---|---|
| `backend/src/ragger/bm25.py` | Eager spaCy load |
| `backend/src/ragger/warmup.py` | Startup warm-up helpers |
| `backend/src/ragger/main.py` | Shared httpx Limits + call warm-up |
| `backend/tests/test_bm25.py` / `test_warmup.py` | Behavioral tests |
| `docs/ops/langfuse-dashboard-qa15.md` | QA-15 recipe |
| `docs/roadmap.md` (+ kanban) | QA-15 In progress → Done after smoke |
| `.agent/context/changes/i-search-latency/*` | Lifecycle |

## Tasks

1. **Warm-up + HTTP reuse** — implement + unit tests; PR A.
2. **QA-15 docs** — Langfuse dashboard from existing spans; PR B (or same small PR if tiny).
3. **Baseline + after smoke** — ~20 golden `/v1/search` on own backend port; p50/p95; cost ≤ $0.20.
4. **implementation-review** → push → ready to merge (no merge).

## Acceptance

- First search after start no longer pays spaCy load (evidence in smoke).
- Soft budget flag unchanged.
- QA-15 doc usable without new env secrets.
- Cost and remaining gaps reported.
