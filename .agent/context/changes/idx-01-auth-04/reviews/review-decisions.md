# Review decisions

## REV-001 — Multivector niezgodny z kontraktem
- Finding: implementation-review.md, schema fidelity
- Severity: medium
- Impact: correctness; kolekcja nie obsługuje kontraktu pojedynczego dense
- Decision: Fix now
- Owner: codex
- Rationale: wymóg dokładnej zgodności kolekcji, bez utraty danych
- Status: verified
- Follow-up: plan.md — weryfikacja schematu; dodać test multivector i guard
- Evidence: ../evidence.md — RED multivector, GREEN 39 testów, niezależny re-review approve
