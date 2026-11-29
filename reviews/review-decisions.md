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
- Evidence: monotoniczny kursor linii i stron w `_page_span`; test powtarzalnej linii; PKO `test_chunking.py`; 2026-11-29

## REV-11 — `page_end` tabel wielostronicowych

- Finding: independent-review-2.md#REV-11
- Severity: major
- Decision: Fix now
- Owner: cursor
- Status: verified
- Evidence: `tables_markdown` → `(page, page_end, md)`; `IngestTable.page_end`; 2026-11-29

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