# Evidence — golden-set-v1

## Weryfikacja (2026-11-29, `cd bench`)

- `uv run pytest -q` → 84 passed (66 przed przeglądem + 18 regresji z REV-001…REV-010).
- `uv run mypy` (strict, src + tests) → no issues; `uv run ruff check .` / `ruff format --check` → czysto.
- Import prawdziwego korpusu: `ragger-bench import ../dane/manifest.yaml --bank-id pko` →
  119 dokumentów (42 bez wykrytej daty), sha256 wszystkich 119 PDF zgodne, 660 stron.
- Celowe psucie reguł (każda zmiana cofnięta):
  - usunięcie `|` z normalizacji → 1 test czerwony,
  - wyłączenie sprawdzania Origin → 1 test czerwony,
  - akceptacja bez walidacji cytatu → 1 test czerwony,
  - `must_abstain` sterowane przez LLM → mutacja równoważna (pola LLM i tak filtruje allowlista), testy zielone,
  - po przeglądzie: zapis zaakceptowanego bez walidacji → 1 czerwony; bez sprawdzania Host → 2;
    review na nieświeżej liście → 3; ponawianie po 401 → 6.

Przegląd implementacji: niezależny agent, runda 1 = revise, 10 ustaleń, wszystkie
naprawione i zweryfikowane — `reviews/review-decisions.md`.

Niezweryfikowane: Docling na prawdziwych PDF (nie zainstalowany: `uv sync --extra extract`),
prawdziwe wywołanie OpenRouter (płatne — czeka na zgodę), CI (GitHub nie tworzy runów, SH-06).

## Regresje łapane przez testy

| Test | Zachowanie | Regresja | Zmiana, która go wywali |
|---|---|---|---|
| `test_quote_matches_despite_pdf_formatting` | cytat z tabeli / przeniesienia / nbsp pasuje (G2) | poprawne case'y odrzucane | usunięcie `|`, łączenia przeniesień lub NFKC z `normalize` |
| `test_quote_with_changed_content_does_not_match` | zmieniona liczba lub odmiana nie pasuje (G2, D-107) | halucynacje przechodzą | dopasowanie rozmyte / lematy |
| `test_quote_present_only_on_another_page_is_rejected` | cytat z innej strony odrzucony (G1) | zła strona w golden secie | sprawdzanie cytatu w całym dokumencie |
| `test_hallucinated_quote_is_rejected` | cytat spoza PDF odrzucony (G1) | benchmark mierzy nieistniejący dowód | pominięcie `contains_quote` |
| `test_evidence_outside_corpus_is_rejected` | nieznany dokument / strona poza zakresem (G1) | odwołania do plików spoza manifestu | brak sprawdzenia manifestu / `pages` |
| `test_document_can_be_referenced_by_file_name` | `doc` jako ścieżka pliku działa | fałszywe odrzucenia | usunięcie `file` z `by_ref` |
| `test_missing_page_cache_is_reported_not_passed` | brak cache stron = błąd, nie sukces | ciche przejście walidacji bez tekstu | traktowanie braku cache jak „OK” |
| `test_schema_only_skips_quote_but_keeps_manifest_rules` | tryb CI nie sprawdza cytatów, ale sprawdza manifest | CI przepuszcza nieznane dokumenty | pominięcie `check_case` w `--schema-only` |
| `test_duplicate_id_is_rejected` / `test_same_question_twice_is_rejected` | duplikaty (G3) | zawyżone metryki | usunięcie `seen_ids` / `seen_queries` |
| `test_inconsistent_case_is_rejected` (10 wariantów) | reguły D-106, enumy, `extra=forbid` (G5) | niespójne case'y abstain/comparison/multi_hop | osłabienie `GoldenCase._consistent` |
| `test_comparison_across_two_banks_passes` | porównanie z 2 banków przechodzi | fałszywe odrzucenia porównań | liczenie banków po dokumentach |
| `test_cli_exit_code_reflects_validation` | kod wyjścia 1 przy błędach | CI zielone mimo błędów | `return 0` w `cmd_validate` |
| `test_quotas_follow_requested_mix` | 150 = suma, ~15% abstain (G7) | brak abstain/porównań | zmiana `DEFAULT_MIX` / zaokrągleń |
| `test_only_valid_unique_candidates_are_kept` | halucynacje, duplikaty i zły JSON odrzucone (G1, G3) | śmieci w kandydatach | pominięcie walidacji w `generate` |
| `test_question_already_in_candidates_is_not_added_again` | dedup względem istniejących (G3) | ponowna generacja tych samych pytań | porównanie tylko w obrębie przebiegu |
| `test_generated_ids_are_unique_and_do_not_reuse_existing` | unikalne `id` | nadpisanie istniejących case'ów | `_next_id` bez `taken` |
| `test_abstain_cases_cannot_be_turned_into_answerable_by_llm` | LLM nie zmieni `kind`/`must_abstain`/`id` (G5, G6) | wstrzyknięte pola z odpowiedzi LLM | usunięcie allowlisty pól |
| `test_page_text_is_framed_as_data_in_prompt` | treść PDF oznaczona jako dane (G6) | prompt injection z PDF | usunięcie ramy `<strona>` / zdania o danych |
| `test_stops_at_call_budget_when_llm_keeps_failing` | limit wywołań (koszt) | niekontrolowany koszt | brak `max_calls` |
| `test_candidates_round_trip_through_yaml` | zapis/odczyt kandydatów bez strat | utrata pól przy zapisie | zmiana serializacji |
| `test_missing_api_key_fails_clearly`, `test_provider_error_does_not_expose_key`, `test_network_error_does_not_expose_key` | klucz nie wycieka w błędach (G6) | sekret w logach/plikach | wklejenie `resp.text` lub wyjątku do komunikatu |
| `test_successful_reply_content_is_returned` | poprawny model i odczyt odpowiedzi | zły model / parser | zmiana `DEFAULT_MODEL` lub ścieżki JSON |
| `test_accept_and_reject_survive_restart` | status i notatka trwałe (G4) | utrata przeglądu | zapis tylko w pamięci |
| `test_corrected_case_is_saved_and_stays_pending` | „popraw” zapisuje edycję | utrata poprawek | ignorowanie `edited` |
| `test_invalid_correction_cannot_be_accepted_and_file_is_unchanged` | zła edycja odrzucona, plik nietknięty (G1, G4) | akceptacja halucynacji | pominięcie `check_case` przy accept |
| `test_renaming_to_an_existing_id_is_refused` | brak kolizji `id` | nadpisanie innego case'u | brak sprawdzenia zajętości |
| `test_interrupted_write_keeps_previous_file` | zapis atomowy, pamięć = dysk (G4) | uszkodzony YAML po awarii | zapis bez pliku tymczasowego |
| `test_server_listens_on_localhost_only` | bind 127.0.0.1 (G6) | serwer w sieci | zmiana `HOST` |
| `test_accept_over_http_persists` | ścieżka HTTP działa | martwy widok | zmiany handlera |
| `test_cross_site_writes_are_refused` | obcy Origin → 403, nie-JSON → 415 (G6) | CSRF z dowolnej strony | usunięcie sprawdzeń |
| `test_page_endpoint_serves_only_manifest_documents` | brak path traversal (G6) | odczyt dowolnych plików | odczyt po nazwie z żądania |
| `test_state_and_page_are_served` | strona i statystyki | martwy widok | zmiany routingu |
| `test_review_page_never_renders_document_text_as_html` | brak `innerHTML` (G6, XSS) | wykonanie HTML z PDF | użycie `innerHTML` |
| `test_promote_writes_only_accepted_cases` | do golden setu tylko zaakceptowane | odrzucone w golden secie | brak filtra statusu |
| `test_promote_writes_nothing_when_an_accepted_quote_no_longer_matches` | nowa wersja PDF blokuje promocję | nieaktualne cytaty w golden secie | zapis bez walidacji |
| `test_polish_effective_dates` (7) | daty „11 września 2026”, „06.03.2026”, błędne → None | złe/zmyślone daty wersji | zmiana parsera |
| `test_import_builds_bench_manifest_pointing_at_downloaded_pdfs` | import: id, typ, data, ścieżka do PDF | manifest wskazuje złe pliki | zmiana bazy ścieżek |
| `test_reimport_replaces_bank_and_keeps_other_banks` | ponowny import bez duplikatów | dublowanie dokumentów | `merge` dopisujący zamiast zastępować |
| `test_single_bank_corpus_skips_comparisons_without_paying_for_them` | brak płatnych wywołań dla niemożliwych porównań (REV-001) | koszt bez efektu | usunięcie sprawdzenia liczby banków |
| `test_kind_that_keeps_failing_is_dropped_after_stall_limit` | typ porzucany po 3 pustych wywołaniach | spalanie budżetu | usunięcie `stalls` |
| `test_auth_payment_or_rate_limit_error_stops_the_run`, `test_provider_status_marks_fatal_errors` | 401/402/429 zatrzymuje przebieg (REV-002) | ciche ponawianie | ignorowanie `fatal` |
| `test_each_successful_call_is_persisted_immediately` | zapis po każdym wywołaniu (REV-003) | utrata opłaconych wyników przy awarii | zapis tylko na końcu |
| `test_ids_already_in_golden_set_are_not_reused` | id unikalne względem golden setu (REV-010) | kolizje z opublikowanymi case'ami | brak `reserved_ids` |
| `test_generate_appends_and_review_decisions_do_not_overwrite_each_other` | współbieżne generate + review (REV-003, G4) | utrata decyzji lub kandydatów | review na liście z pamięci |
| `test_editing_an_accepted_case_is_still_validated` | edycja zaakceptowanego walidowana (REV-004) | zepsuty case jako accepted | walidacja tylko dla akcji accept |
| `test_malformed_candidates_file_is_refused_not_overwritten` | zły plik nie jest nadpisywany (REV-006) | utrata pliku przeglądu | traktowanie złego pliku jak pustego |
| `test_foreign_host_header_is_refused` | DNS rebinding zablokowany (REV-005, G6) | odczyt danych przez obcą stronę | brak sprawdzenia Host |
| `test_malformed_review_requests_get_400`, `test_bad_content_length_does_not_crash_server` | złe żądania → 4xx, serwer działa (REV-007) | wywrotka handlera | parsowanie poza try |
| `test_hostile_pdf_text_is_returned_as_json_data` | wrogi HTML z PDF to dane (REV-009, G6) | XSS | zmiana content-type / render HTML |
| `test_promote_does_not_overwrite_published_version` | opublikowana wersja chroniona, `--version` walidowane (REV-008) | ciche nadpisanie golden-v1 / zapis poza katalog | brak sprawdzenia istnienia / regexu |
