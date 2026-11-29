# Review decisions

## REV-01 — integralność owner
- Finding: zewnętrzny r0-search-review.md REV-01 (dostarczony przez właściciela).
- Severity: high; impact: utrata danych/dostępu.
- Decision: Fix now; Owner: koordynator.
- Rationale: upsert nie może zmienić właściciela istniejącego ID.
- Status: verified; Follow-up: plan.md krok 1.
- Evidence: evidence.md, test_other_owner_cannot_replace_existing_chunk; 61 PASS real Qdrant.

## REV-02 — słownik BM25
- Finding: zewnętrzny r0-search-review.md REV-02.
- Severity: high; impact: błędny retrieval po utracie słownika.
- Decision: Fix now; Owner: koordynator.
- Rationale: UUID słownika zapisany w SQLite i niewidocznym markerze kolekcji; mismatch fail-closed. Trwały wolumen wymagany, wdrożenie Render poza zakresem.
- Status: verified; Follow-up: plan.md krok 1.
- Evidence: evidence.md, test_dictionary_epoch_must_match_collection; 61 PASS real Qdrant.

Pozostałe ustalenia zewnętrznego review nie są zamykane przez ten etap; REV-03 poprawione to_thread, REV-07 obsłuży IDX-03. REV-04/05/06/08/09/10 pozostają w raporcie źródłowym do decyzji właściciela; nie nadano im Skip.
