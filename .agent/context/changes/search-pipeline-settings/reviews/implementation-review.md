# Implementation review — search-pipeline-settings

**Verdict:** Approve (same-session second pass; not an independent reviewer agent)

## Checks
- Optional `pipeline` preserves default SimplyBot path when omitted.
- Gemini path reuses Decisions `noul` + allowlist; rejects unknown models with 422.
- Reasoning: Decisions models; response rejects if `reasoning_tokens` present; cost soft-cap.
- UI panel + localStorage; BM25/kNN validation; wired to Search and Answer.
- Langfuse `search_outcome` / decision span carry pipeline metadata.
- Tests: unit pytest + Vitest green; live smoke script present (owner runs with key).

## Residual
- Integration tests need live Qdrant fixture.
- Live Drex vs Gemini smoke + cost ≤ $0.10 not executed here (no stack restart / no key in session).
