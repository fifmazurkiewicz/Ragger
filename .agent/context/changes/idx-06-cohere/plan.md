# IDX-06 — approved bounded change

Owner approved in chat: Cohere after Drex, top five, SSE/JSON stage, no-key fallback,
mock HTTP tests, PR → CI → merge; no full bench and no roadmap edits.

Use existing httpx client and SecretStr settings, no new dependencies. Integrate
IDX-05 from origin/feat/f2-drex-noul because it is absent from main. Use direct
Cohere API with rerank-v5.0-fast (official equivalent of rerank-5-fast).
Retain top_k input compatibility, cap returned results at min(top_k, 5).
Fallback also covers HTTP, timeout and malformed responses, without retry.

## Failure scenarios / regression table

Source: owner acceptance, docs/testing-strategy.md (ACL, secrets, SSE), Cohere API.
Ratings do not lower existing test depth.

| Behavior / failure | Impact | Likelihood | Check |
|---|---|---|---|
| Survivor ranking or index mapping wrong | medium | high | Mock HTTP exact ordered IDs and scores |
| Missing key prevents search | medium | medium | No HTTP, original order, max five, trace flag |
| Timeout/429/malformed/duplicate/out-of-range score response | medium | medium | Fallback with unchanged order, no retries |
| Rejected / unauthorized content sent to provider (abuse) | high | medium | API survivor test + existing real Qdrant ACL suite |
| Credentials or provider error body exposed (abuse) | high | low | Synthetic Cohere secret added to QA-24 suite |
| SSE/JSON stages disagree | medium | high | Both transports with and without key |
| Empty survivors incur cost | medium | low | No-call empty-input check |

- [x] Integrate IDX-05; write failing mock test.
- [x] Minimal adapter, wiring, stage/trace/timing and settings.
- [ ] Contract/setup/diagram, full backend checks and independent review.
- [ ] Push, PR, green CI, merge and main CI.
