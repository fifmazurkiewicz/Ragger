# Decisions — i-search-latency

| ID | Decision | Rationale |
|---|---|---|
| D-I1 | Soft 2 s budget stays UI-only flag | Owner 2026-12-07 |
| D-I2 | Do not re-land Drex batching | Already on `main` (#166) |
| D-I3 | Eager-load spaCy in `PolishBM25.__init__` when `nlp` omitted | Removes lazy cold start from first query |
| D-I4 | Lifespan warm-up: BM25 query + Qdrant `get_collection` + OpenRouter models GET + tiny `embed_query("warmup")` | Models/BM25/connections; paid warm is one short embed |
| D-I5 | Explicit httpx keepalive Limits on shared client | Reuse connections without new clients |
| D-I6 | Keep existing query embed LRU; no second cache | Already present |
| D-I7 | QA-15 = docs/ops dashboard recipe from existing spans | No new secrets |
| D-I8 | Smoke ≤ $0.20; ~20 golden queries split before/after | Owner cost cap |
| D-I9 | Out of scope: Track B, CORE-17, API-05/MCP | Owner phase I rules |
