# Progress — i-search-latency

- **Status:** Smoke PASS + CI green — ready to merge (koordynator); nie mergować agentem
- **Branch:** `feat/i-search-latency` (from `origin/main`)
- **Verified:** Drex Decisions batching already on main (`9103269` / PR #166); query embed cache + shared httpx already exist.

## Log

| When | Note |
|---|---|
| 2026-12-07 | Worktree clean on prior branch; switched to `feat/i-search-latency`. Frame/research/decisions/plan written. Implementing warm-up + QA-15 docs. |
| 2026-12-07 | Warm-up + outcome spans + QA-15 docs. Live smoke: before p50 1816 ms; after first-query BM25/kNN 388 ms (vs cold 4.1 s). Independent review: Approve. Roadmap QA-15 In progress (Done dopiero po merge+owner jeśli wymaga obrazu docker). |
