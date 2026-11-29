# Review decisions

## REV-001 — Unsupported advertised Node minimum
- Finding: implementation-review.md, P2
- Severity: medium
- Impact: native installation fails on documented Node 22.12.
- Decision: Fix now
- Owner: skeleton implementation agent
- Rationale: match jsdom/ESLint engines; support Node ^22.22.2 || ^24.15.0; CI/Compose use Node 24.
- Status: verified
- Follow-up: synchronize package, lock, development requirements; rerun npm ci/checks.
- Evidence: ../evidence.md
