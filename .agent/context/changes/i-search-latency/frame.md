# Frame — Faza I: latencja wyszukiwania + QA-15

## Observed problem

Live search latency ≈ **3.4 s** against a **soft 2 s** UI budget (flag only). Stage split: BM25‖kNN ~923 ms warm / ~4.1 s cold, Drex Max ~2043 ms, Cohere ~435 ms. Cold start of BM25/kNN dominates first request after process start.

## Affected users / systems

- Interactive Search / Answer playground and SimplyBot `/v1/search` clients.
- Operators reading Langfuse (QA-15) for stage latency/cost and abstain rate.

## Constraints (owner 2026-12-07)

- Soft time budgets: flag/log only; do not abort answers.
- Do not touch Track B, product ontology (CORE-17), or MCP (API-05).
- Paid calls: smoke only, total ≤ $0.20; full golden/bench = owner.
- Do not restart shared `apps` / `ragger-local` stack; own ports if needed.
- Small PRs; no merge by agent.

## Success criteria

1. Startup warm-up removes spaCy/BM25/connection cold path from first search.
2. Confirm Drex Decisions batching already on `main`; keep soft 2 s UI flag.
3. Query embedding cache and shared HTTP client remain / are explicit.
4. QA-15: Langfuse dashboard configuration documented (no new secrets).
5. Smoke p50/p95 on ~20 golden queries before/after within cost cap; report cost.
6. Roadmap QA-15 → In progress, Done only after smoke PASS.

## Assumptions

- Dominant cold local cost is lazy `pl_core_news_sm` load in `PolishBM25`.
- Provider-side model cold start for embeddings needs a tiny paid warm embed.
- Drex wall time (~2 s) is provider-bound even with parallel batches of 16.

## Competing explanations

| Hypothesis | Implication |
|---|---|
| Lazy spaCy load | Eager load + BM25 query at lifespan |
| New HTTP clients per call | Already shared; make keepalive Limits explicit |
| Missing Drex batching | Already merged (#166); verify only |
| Embedding re-fetched every time | Query LRU cache already exists; verify |
| Soft budget wrongly hard | UI already soft; keep |
