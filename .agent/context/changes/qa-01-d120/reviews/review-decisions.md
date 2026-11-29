# Review decisions

## D120-R1 — sprzeczny opis input
- Finding: implementation-review.md
- Severity: medium
- Impact: plan fidelity
- Decision: Fix now
- Owner: implementation agent
- Rationale: D-120 zatwierdza pełną treść, stary zapis wprowadzał w błąd.
- Status: verified
- Follow-up: ../progress.md
- Evidence: r2-langfuse/progress.md opisuje jawny input/output i brak backendu answer.

## D120-R2 — formatowanie main blokuje CI
- Finding: CI 46314143735 frontend format:check
- Severity: medium
- Impact: operations
- Decision: Fix now
- Owner: implementation agent
- Rationale: bez osłabiania checków uruchomić istniejący formatter na trzech wskazanych plikach.
- Status: verified
- Follow-up: ../progress.md
- Evidence: App.tsx, AppShell.test.tsx, nav.ts; diff wyłącznie formatowania. Frontend lint/format/typecheck, 49 tests, build passed.
