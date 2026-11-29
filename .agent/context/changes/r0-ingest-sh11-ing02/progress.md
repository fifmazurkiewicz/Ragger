# Progress — r0-ingest (SH-11, ING-02, ING-03, ING-01)

## Niezależny review 2

- [x] REV-09…13, 15: Fix now → `reviews/review-decisions.md` (zaakceptowane przez koordynatora)
- [x] REV-14: lesson w progress + review-decisions
- [x] REV-04 re-extract: accepted risk (bench extract --force)
- [x] `independent-review-2.md` w repo
- [x] `docker build` + rozmiar **3.76GB**
- [x] `test_chunking_unit.py` w CI `backend-ingest`

## ING-01 (b632461) — weryfikacja zakresu

Zaakceptowane przez koordynatora — kontynuacja bez bramki akceptacji.

| Wymaganie | Stan |
|---|---|
| POST `/v1/documents` mixed batch 202 | OK |
| Pliki `{uuid}.pdf` pod `RAGGER_DATA_DIR` | OK |
| SQLite wg `schema.sql` | OK |
| Worker poza pętlą (`asyncio.to_thread`) | OK |
| Statusy + `error_code` | OK (+ `ChunkingError`) |
| GET `/v1/jobs/{id}`, SSE events | OK |
| GET chunks 409/404 | OK |
| ING-05 idempotentny retry indeksu | OK (`test_index_retry_is_idempotent`) |
| Uszkodzony PDF → `failed` | OK |

## Uwagi REV-14

- Nagłówek tabeli szerszy niż `MAX_TABLE_CHARS` (8000) może dać chunk dłuższy niż limit (D-78).
- Pojedyncza linia >1500 znaków dzielona co 1500 bez granic słów.

## Dowód (2026-11-29)

- Backend: `pytest` 53 passed, ruff, mypy
- Push `feat/r0-ingest` → CI PR #3