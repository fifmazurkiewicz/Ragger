# IDX-06 review decisions

## REV-001 — Compose key propagation

- Finding: implementation-review.md#rev-001
- Severity: medium
- Impact: operations; configured Compose deployments always fall back.
- Decision: Fix now
- Owner: implementation agent, within owner-approved IDX-06 scope
- Rationale: Compose allowlists environment; the new backend key must be passed.
- Status: verified
- Follow-up: ../progress.md
- Evidence: ../evidence.md — synthetic Compose interpolation passes.
