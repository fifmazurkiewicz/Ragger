# Review decisions

## REV-001 — Fałszywy cytat w abstencji

- Finding: implementation-review.md, pierwsza runda niezależnego review.
- Severity: medium
- Impact: correctness — źródło innej części mogło przypisać dowód do odmowy.
- Decision: Fix now
- Owner: implementation agent
- Rationale: aktywne mogą być tylko cytaty zwalidowane przez sources danej części.
- Status: verified
- Follow-up: ../progress.md, `_global_text` mapuje tylko sources, inne numery neutralizuje.
- Evidence: ../evidence.md; test_abstaining_part_cannot_cite_other_parts_evidence red/green.
