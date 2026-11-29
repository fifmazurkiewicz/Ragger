# Review decisions — golden-set-v1

Kanoniczny rekord dyspozycji (agent-toolkit `review-decisions`). Widok: `review-decisions-kanban.html`.

## REV-001 — Generator utyka na niemożliwym typie (comparison przy 1 banku)

- Finding: `implementation-review.md` #1
- Severity: medium
- Impact: operations/cost
- Decision: Fix now
- Owner: Claude (implementacja); właściciel: Filip
- Rationale: Przed pętlą pomijane `comparison` (<2 banki) i `multi_hop` (brak 2 stron); typ porzucany po 3 pustych wywołaniach
- Status: verified
- Follow-up: —
- Evidence: `bench/tests` — test_single_bank_corpus_skips_comparisons_without_paying_for_them, test_kind_that_keeps_failing_is_dropped_after_stall_limit; pełny zestaw 84 passed (2026-11-29)

## REV-002 — Ciche ponawianie po 401/402/429

- Finding: `implementation-review.md` #2
- Severity: medium
- Impact: operations/cost
- Decision: Fix now
- Owner: Claude (implementacja); właściciel: Filip
- Rationale: `LLMError.fatal` dla 401/402/403/429 przerywa przebieg; 3 błędy z rzędu też przerywają; kod wyjścia 1
- Status: verified
- Follow-up: —
- Evidence: `bench/tests` — test_auth_payment_or_rate_limit_error_stops_the_run, test_provider_status_marks_fatal_errors; mutacja: 6 testów czerwonych; pełny zestaw 84 passed (2026-11-29)

## REV-003 — generate i review nadpisują sobie zapisy

- Finding: `implementation-review.md` #3
- Severity: high
- Impact: correctness/data loss
- Decision: Fix now
- Owner: Claude (implementacja); właściciel: Filip
- Rationale: `update_candidates` (flock + read-modify-write); review czyta świeży plik przy każdej akcji i w `state`; generate zapisuje po każdym wywołaniu
- Status: verified
- Follow-up: —
- Evidence: `bench/tests` — test_generate_appends_and_review_decisions_do_not_overwrite_each_other, test_each_successful_call_is_persisted_immediately; mutacja: 3 czerwone; pełny zestaw 84 passed (2026-11-29)

## REV-004 — Edycja zaakceptowanego case'u bez walidacji

- Finding: `implementation-review.md` #4
- Severity: medium
- Impact: correctness
- Decision: Fix now
- Owner: Claude (implementacja); właściciel: Filip
- Rationale: Pełna walidacja zawsze, gdy wynikowy status to `accepted`
- Status: verified
- Follow-up: —
- Evidence: `bench/tests` — test_editing_an_accepted_case_is_still_validated; mutacja: 1 czerwony; pełny zestaw 84 passed (2026-11-29)

## REV-005 — Brak sprawdzania Host (DNS rebinding)

- Finding: `implementation-review.md` #5
- Severity: medium
- Impact: security
- Decision: Fix now
- Owner: Claude (implementacja); właściciel: Filip
- Rationale: 421 dla Host spoza `127.0.0.1:<port>` / `localhost:<port>` na GET i POST
- Status: verified
- Follow-up: —
- Evidence: `bench/tests` — test_foreign_host_header_is_refused; mutacja: 2 czerwone; pełny zestaw 84 passed (2026-11-29)

## REV-006 — Zniekształcony plik kandydatów czytany jako pusty i nadpisywany

- Finding: `implementation-review.md` #6
- Severity: medium
- Impact: correctness/data loss
- Decision: Fix now
- Owner: Claude (implementacja); właściciel: Filip
- Rationale: `CandidateFileError`; CLI kończy się kodem 2 bez zapisu
- Status: verified
- Follow-up: —
- Evidence: `bench/tests` — test_malformed_candidates_file_is_refused_not_overwritten; pełny zestaw 84 passed (2026-11-29)

## REV-007 — Zły Content-Length / `yaml` nie-tekst wywraca handler

- Finding: `implementation-review.md` #7
- Severity: low
- Impact: operations
- Decision: Fix now
- Owner: Claude (implementacja); właściciel: Filip
- Rationale: Parsowanie w try → 413; `yaml` musi być tekstem → 400
- Status: verified
- Follow-up: —
- Evidence: `bench/tests` — test_bad_content_length_does_not_crash_server, test_malformed_review_requests_get_400; pełny zestaw 84 passed (2026-11-29)

## REV-008 — promote nadpisuje opublikowaną wersję

- Finding: `implementation-review.md` #8
- Severity: low
- Impact: correctness
- Decision: Fix now
- Owner: Claude (implementacja); właściciel: Filip
- Rationale: Odmowa, gdy plik istnieje; `--force` albo `--version golden-vN` (walidowane)
- Status: verified
- Follow-up: —
- Evidence: `bench/tests` — test_promote_does_not_overwrite_published_version; pełny zestaw 84 passed (2026-11-29)

## REV-009 — Test XSS tylko statyczny

- Finding: `implementation-review.md` #9
- Severity: low
- Impact: security/test depth
- Decision: Fix now
- Owner: Claude (implementacja); właściciel: Filip
- Rationale: Dodany test: wrogi HTML z PDF wraca jako dane JSON z `nosniff`; render przez `textContent` bez zmian
- Status: verified
- Follow-up: —
- Evidence: `bench/tests` — test_hostile_pdf_text_is_returned_as_json_data; pełny zestaw 84 passed (2026-11-29)

## REV-010 — id unikalne także względem golden setu

- Finding: `implementation-review.md` #10
- Severity: low
- Impact: plan fidelity
- Decision: Fix now
- Owner: Claude (implementacja); właściciel: Filip
- Rationale: `reserved_ids` z `golden/golden-v*.yaml` w generatorze
- Status: verified
- Follow-up: —
- Evidence: `bench/tests` — test_ids_already_in_golden_set_are_not_reused; pełny zestaw 84 passed (2026-11-29)


## REV-011 — QA-24 poza tabelą roadmapy

- Finding: `implementation-review.md` — Handoff R0
- Severity: low
- Impact: correctness
- Decision: Fix now
- Owner: Codex
- Rationale: Zadanie musi pozostać w tabeli Markdown.
- Status: verified
- Follow-up: usunięto pustą linię przed QA-24; odświeżono roadmap-kanban.html
- Evidence: kontrola ciągłości tabeli i `git diff --check` PASS (2026-11-29)
