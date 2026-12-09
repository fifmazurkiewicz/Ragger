# Implementation review — i-search-latency

- **Base:** `origin/main` (`7c5a09e`)
- **Reviewer:** independent Task subagent (approve) + author pass after minors
- **Outcome:** Approve

## Findings

| ID | Severity | Disposition |
|---|---|---|
| IR-01 | Minor | Keep intentional: wire `debug` into `_answer` (was undefined / dead) |
| IR-02 | Minor | Fixed: assert `search_outcome` in langfuse search test |
| IR-03 | Info | Lazy `nlp is None` belt kept |
| IR-04 | Minor | Fixed: `SEARCH_BUDGET_MS` constant + FE sync comment |
| IR-05 | Minor | Fixed: progress/evidence sync |

No blockers/majors. Soft budget, warm-up, QA-15 docs, no Track B/CORE-17/MCP.

## Verification

- Unit: warmup + langfuse + answer tests green after fixes
- Live smoke: see `../evidence.md` (first query post-warmup BM25/kNN ~388 ms)
