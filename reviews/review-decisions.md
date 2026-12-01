# Review decisions — feat/r0-ingest (kanoniczny)

Dyspozycje koordynatora dla niezależnego review 2 (`independent-review-2.md`).
Szczegóły historyczne REV-01…08: `.agent/context/changes/r0-ingest-sh11-ing02/reviews/review-decisions.md`.

## REV-09 — Rozjazd indeksów tabel (IndexError)

- Finding: independent-review-2.md#REV-09
- Severity: major
- Decision: Fix now
- Owner: cursor
- Status: verified
- Evidence: dopasowanie tabel po `ordinal` w markdownie; bez filtra `page>=1` w `ingest_pdf`; usunięty fallback; `test_chunking_unit.py`; 2026-11-29

## REV-10 — Heurystyka `page`/`page_end` tekstu

- Finding: independent-review-2.md#REV-10
- Severity: major
- Decision: Fix now
- Owner: cursor
- Status: verified
- Evidence: monotoniczny kursor; `page=hits[0]`, `page_end` z MAX (REV-17); `test_multi_page_text_chunk_uses_start_page`; 2026-11-29

## REV-11 — `page_end` tabel wielostronicowych

- Finding: independent-review-2.md#REV-11
- Severity: major
- Decision: Fix now
- Owner: cursor
- Status: verified
- Evidence: `tables_markdown` → `(page, page_end, md)`; brak `prov` → `ValueError` (nie cicha strona 1); 2026-11-29

## REV-12 — Brak testów chunkingu w CI

- Finding: independent-review-2.md#REV-12
- Severity: major
- Decision: Fix now
- Owner: cursor
- Status: verified
- Evidence: `tests/test_chunking_unit.py` w jobie `backend-ingest`; 2026-11-29

## REV-13 — Pusty PDF, tytuł, backslashe

- Finding: independent-review-2.md#REV-13
- Severity: minor
- Decision: Fix now
- Owner: cursor
- Status: verified
- Evidence: `ChunkingError(empty_text_layer)`, worker `error_code`; tytuł jawny nie zjada H1; `_sanitize_title`; 2026-11-29

## REV-14 — Miękki limit tabeli i długie linie

- Finding: independent-review-2.md#REV-14
- Severity: minor
- Decision: Record as lesson
- Owner: Filip
- Status: accepted
- Rationale: nagłówek > `MAX_TABLE_CHARS` może przekroczyć limit; linie bez spacji cięte co 1500 — udokumentowane w `progress.md` przy D-78
- Re-evaluation trigger: ING-07 tuning chunków

## REV-15 — Dokumentacja review / SH-11 Done bez `docker build`

- Finding: independent-review-2.md#REV-15
- Severity: minor
- Decision: Fix now
- Owner: cursor
- Status: verified
- Evidence: poprawiony `implementation-review-ing03.md`; `docker build` OrbStack 3.76GB; końce linii `.dockerignore`/`pyproject.toml`; roadmap SH-11; 2026-11-29

## REV-04 (otwarte ryzyko, review 2)

- Finding: independent-review-2.md#REV-15 (REV-04)
- Severity: major (wcześniej)
- Decision: Accepted risk
- Status: accepted
- Rationale: kształt cache `docling_pages` przywrócony; re-extract korpusu przy `bench extract --force` — właściciel
- Re-evaluation trigger: bench extract --force na PKO

## REV-16 … REV-23 (review 3)

Źródło: `.agent/context/changes/r0-ingest-sh11-ing02/reviews/independent-review-3.md`. Dyspozycja koordynatora: Fix now (REV-16…22), REV-23 wg uznania.

### REV-16 — Wyścig snapshot/subskrypcja SSE

- Severity: major | Decision: Fix now | Status: verified
- Evidence: `subscribe` przed snapshotem; pomijanie `updated_at` < snapshot; `test_job_sse_completed_during_subscribe_gap_emits_terminal`

### REV-17 — `_page_span`: strona początkowa chunka

- Severity: major | Decision: Fix now | Status: verified
- Evidence: `page=hits[0]`; `test_multi_page_text_chunk_uses_start_page`; korekta REV-10

### REV-18 — Joby po restarcie / completed bez indeksu

- Severity: major | Decision: Fix now | Status: verified
- Evidence: `fail_incomplete_jobs` przy `build_state`; GET chunks 503 `index_unavailable`; testy restart i pusty indeks

### REV-19 — `parse_failed` vs niedostępny ingest

- Severity: minor | Decision: Fix now | Status: verified
- Evidence: `ingest_unavailable` + log typu; `test_corrupt_minimal_pdf_fails_ingest` (CI Docling)

### REV-20 — Zapis PDF przed transakcją

- Severity: minor | Decision: Fix now | Status: verified
- Evidence: `try/except` per plik, `remove_pdf`, `rejected`/`storage_error`

### REV-21 — Kontrakt błędów SSE i multipart

- Severity: minor | Decision: Fix now | Status: verified
- Evidence: `event: error` w streamie; `starlette_http_exception_handler`; bezpieczny `validation_exception_handler`

### REV-22 — SQLite współbieżność i ścieżki

- Severity: minor | Decision: Fix now | Status: verified
- Evidence: `threading.Lock` w `_run_tx`; `Path.is_relative_to` w `job_doc_path`

### REV-23 — Nazwy `.` / `..`

- Severity: nit | Decision: Fix now | Status: verified
- Evidence: `validate_pdf_upload` odrzuca `.` i `..`

## F2-REV-01 — job `/v1/records` → 404 po dodaniu ACL jobów (PR #197)

- Finding: niezależny review PR #197, pkt 1 (`api/ingest.py` `_get_visible_job`, `api/records.py`)
- Severity: important (regresja w PR)
- Decision: Fix now
- Owner: claude
- Status: verified
- Evidence: job dokumentu bez grup widoczny jak przed F2; `test_auth07_catalog_acl.py::test_records_caller_still_reads_its_own_job` (mutacja: bez poprawki FAIL); 2026-12-01

## F2-REV-02 — `/v1/records` bez ACL, globalny `external_id`

- Finding: niezależny review PR #197, pkt 2 (`api/records.py:94-96`)
- Severity: pre_existing
- Decision: Defer (R5, z dedupem `external_id` ING-09)
- Owner: właściciel (Filip) do potwierdzenia
- Status: open
- Evidence: opisane w `docs/acl.md` („Poza regułą”); re-ewaluacja przy pracy nad `external_id`/records albo pierwszym kliencie `/v1/records` z więcej niż jedną aplikacją

## F2-REV-03 — `docs/acl.md` nie wspominał `/v1/records`

- Severity: nit | Decision: Fix now | Status: verified
- Evidence: sekcja „Poza regułą” w `docs/acl.md`

## F2-REV-04 — dokumenty `user:<id>` niewidoczne w trybie lokalnym

- Severity: nit | Decision: Defer (udokumentowane) | Status: open
- Evidence: `docs/acl.md`; re-ewaluacja, gdy tryb lokalny ma obsługiwać dane z trybu z kluczami

## F3 — tura głosowa `/v1/answer` (niezależny reviewer, 2026-12-01)

## F3-REV-01 — pierwsze pobranie promptu `answer_voice` anulowane przez budżet

- Severity: major | Decision: Fix now | Status: verified
- Evidence: `asyncio.shield` na `PromptLoader.get` w `answer_llm.py`; `test_stalled_prompt_fetch_is_cached_for_the_next_voice_turn` (pada bez poprawki)

## F3-REV-02 — `request_started` przesunięty na wejście żądania (zmiana metryk TTFT tekstu)

- Severity: minor | Decision: Fix now | Status: verified
- Evidence: przywrócony start przed `search()`; budżet liczony osobno od wejścia

## F3-REV-03 — `except TimeoutError` przy rewrite także w stylu `text`

- Severity: minor | Decision: Fix now | Status: verified
- Evidence: tylko `voice` łapie timeout, `text` propaguje jak dotąd

## F3-REV-04 — gotowa odpowiedź tracona na granicy budżetu

- Severity: minor | Decision: Fix now | Status: verified
- Evidence: `break` po `AnswerComplete` w `answer_api.py`

## F3-REV-05 — `answer_timeout` zapisywany w rozmowie jak abstencja

- Severity: minor | Decision: Defer (udokumentowane, spójne z `answer_unavailable`) | Status: open
- Evidence: `docs/api/voice-channel.md`; re-ewaluacja, gdy historia rozmowy zacznie rozróżniać tury zdegradowane

## F3-REV-06 — dokument przypisywał budżetowi router i zawyżał edytowalność promptu

- Severity: minor | Decision: Fix now | Status: verified
- Evidence: `docs/api/voice-channel.md` — co obejmuje budżet, budżet zużyty przez retrieval, prompt nie w panelu admina

## F3-REV-07 — testy: rewrite bez asercji jakości, brak ścieżki `text` + stream

- Severity: minor | Decision: Fix now | Status: verified
- Evidence: rewrite ograniczony do ⅓ budżetu, test sprawdza oryginalne pytanie i `degraded == []`; `text` sparametryzowany `stream_tokens`

## F3-REV-08 — `anext()` tworzony przed sprawdzeniem budżetu

- Severity: nit | Decision: Fix now | Status: verified
- Evidence: `_remaining()` przed `anext()` w `_events_within`

## F4-REV-01 — sprawdzenie cytatów po pozycji zamiast `chunk_id`

- Severity: minor | Decision: Fix now | Status: verified
- Evidence: `enforce_cited_evidence` mapuje źródła po `chunk_id` (generator cytuje prefiks `fragments[:5]`); `test_answer_abstain_threshold.py` — review własny (drugi przebieg, nie niezależny agent)

## F4-REV-02 — przy `stream_tokens` tokeny słabej odpowiedzi idą przed ramką „Nie wiem.”

- Severity: minor | Decision: Defer (zgodne z kontraktem: `token` to podgląd, `answer` rozstrzyga — `docs/api/voice-channel.md`; tak samo dziś przy `answer_invalid`) | Status: open
- Evidence: UI zastępuje tekst payloadem `answer`; re-ewaluacja, gdy kanał głosowy zacznie czytać tokeny bez przerywania na `answer`

## F4-REV-03 — prompt kazał cytować `[n]` w pytaniu doprecyzowującym, a abstain nie ma `sources`

- Severity: minor | Decision: Fix now | Status: verified
- Evidence: `prompts/answer.md` — pytanie bez kwot i `[n]`; kontrakt serwera `test_answer_llm.py::test_conflicting_fragments_clarification_abstain_preserves_question`

## G2 — poprawki answer/abstain/prompt po macierzy TOiPA G1 (niezależny reviewer, 2026-12-01)

## G2-REV-01 — tokeny `stream_tokens` omijały `clarification_only` (UI trzymał podgląd)

- Severity: major | Decision: Fix now | Status: verified
- Evidence: `useRaggerWorkspace.ts` — ramka `answer` zawsze zastępuje tekst ze strumienia (wcześniej `prev || payload.text` zostawiał podgląd, wbrew opisowi F4-REV-02); vitest/lint/build zielone. Brak testu hooka (brak harnessu dla `useRaggerWorkspace`) — luka zgłoszona w PR

## G2-REV-02 — podział zdań po skrótach („np.”) ucinał pytanie doprecyzowujące

- Severity: major | Decision: Fix now | Status: verified
- Evidence: `clarification_only` usuwa człony z kwotą/`[n]` zamiast składać pytania; bez podziału po np./r./nr/tzw./ok./zob./tj./m.in. — `test_answer_llm.py::test_clarification_mixed_with_rates_keeps_only_the_question`

## G2-REV-03 — pytanie zakończone cudzysłowem/nawiasem, w osobnej linii lub po myślniku → „Nie wiem.”

- Severity: minor | Decision: Fix now | Status: verified
- Evidence: podział także przed `”"»)]`, na `\n` i ` — `; przypadki w tym samym teście parametryzowanym

## G2-REV-04 — `_AMOUNT` nie łapał „proc.”, „procent”, „złotych”, „euro”

- Severity: minor | Decision: Fix now | Status: verified
- Evidence: rozszerzone jednostki; „30 dni” (terminy) świadomie poza filtrem — prompt nadal zabrania terminów w dopytaniu

## G2-REV-05 — tytuł dokumentu (z nazwy pliku) jako nowe pole kontekstu LLM

- Severity: nit | Decision: Fix now | Status: verified
- Evidence: pole `*_untrusted` (ING-06), limit `TITLE_MAX = 200` — `test_answer_llm.py::test_hostile_long_title_stays_untrusted_and_capped`
