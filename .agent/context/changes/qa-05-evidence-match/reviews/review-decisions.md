# Review decisions — QA-05 evidence match

Źródło ustaleń: `independent-review.md`. Dyspozycja koordynatora 2026-11-29.

## REV-01 — SearchFragment odrzuca pola OpenAPI

- Finding: `independent-review.md#REV-01`
- Severity: major
- Impact: correctness / blokuje QA-22
- Decision: Fix now
- Owner: cursor
- Rationale: parsowanie odpowiedzi `/v1/search` bez `extra=ignore` kończy się ValidationError
- Status: verified
- Evidence: `SearchFragment` + `test_search_fragment_parses_full_api_payload`

## REV-02 — Podciąg cytatu bez granic kwot

- Finding: `independent-review.md#REV-02`
- Severity: major
- Impact: correctness (zawyżony hit@k)
- Decision: Fix now
- Owner: cursor
- Rationale: lookbehind/lookahead na znormalizowanym tekście
- Status: verified
- Evidence: `contains_quote`, `test_contains_quote_rejects_numeric_substrings`

## REV-03 — Test golden tautologiczny

- Finding: `independent-review.md#REV-03`
- Severity: major
- Impact: plan fidelity / test coverage
- Decision: Fix now
- Owner: cursor
- Rationale: fixture Docling + test cache stron ze skip; poprawione liczby w evidence.md
- Status: verified
- Evidence: `test_quote_in_docling_table_fixture`, `test_golden_v1_all_quotes_on_cached_pages`

## REV-04 — Cytaty wielostronicowe w golden-v1

- Finding: `independent-review.md#REV-04`
- Severity: minor
- Impact: correctness danych (QA-04)
- Decision: Record as lesson
- Owner: Filip
- Rationale: matcher działa poprawnie; krótkie cytaty wymagają przeglądu w QA-04
- Status: accepted
- Re-evaluation trigger: przegląd golden-v1 (D-118)

## REV-05 — Ograniczenia normalize (e-mail, ter- minie, ----)

- Finding: `independent-review.md#REV-05`
- Severity: minor
- Impact: correctness (marginalne)
- Decision: Fix now
- Owner: cursor
- Rationale: udokumentowane w plan.md § znane ograniczenia
- Status: verified

## REV-06 — Priorytet miss_reason w match_any

- Finding: `independent-review.md#REV-06`
- Severity: minor
- Impact: diagnostyka QA-22
- Decision: Fix now
- Owner: cursor
- Rationale: `PAGE_OUT_OF_RANGE` przed `QUOTE_NOT_FOUND`
- Status: verified
- Evidence: `test_match_any_prefers_page_miss_over_quote_miss`

## REV-07 — Nieodwzorowany UUID w doc_id_map

- Finding: `independent-review.md#REV-07`
- Severity: minor
- Impact: diagnostyka konfiguracji
- Decision: Fix now
- Owner: cursor
- Rationale: test dokumentuje `wrong_document`; jawny wyjątek odłożony do QA-22
- Status: verified
- Evidence: `test_unmapped_uuid_yields_wrong_document`

## REV-08 — Decyzja: cytat rozcięty chunkiem

- Finding: `independent-review.md#REV-08`
- Severity: minor
- Impact: plan fidelity
- Decision: Fix now
- Owner: cursor
- Rationale: D-119 w plan.md
- Status: verified

## REV-09 — match_all_evidence martwy kod

- Finding: `independent-review.md#REV-09`
- Severity: minor
- Impact: complexity
- Decision: Fix now
- Owner: cursor
- Rationale: usunięto do czasu QA-22
- Status: verified