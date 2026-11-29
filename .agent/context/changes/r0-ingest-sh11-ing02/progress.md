# Progress — r0-ingest (SH-11, ING-02, ING-03, ING-01)

## Niezależny review 3 (zaakceptowane przez koordynatora)

- [x] REV-16…18: SSE, `_page_span`, restart/interrupted + 503 chunks — Fix now + testy regresji
- [x] REV-19…22: ingest_unavailable, storage_error, SSE error, lock SQLite — Fix now
- [x] REV-23: odrzucenie `.` / `..`
- [x] REV-11 (review-2): tabele bez `prov` — błąd zamiast strony 1
- [x] REV-10 status skorygowany w `reviews/review-decisions.md`
- [x] `independent-review-3.md` w repo
- [x] Dyspozycje REV-16…23 w `reviews/review-decisions.md`

## Niezależny review 2

- [x] REV-09…13, 15: Fix now → `reviews/review-decisions.md`
- [x] REV-14: lesson (D-78 poniżej)
- [x] REV-04 re-extract: accepted risk (bench extract --force)
- [x] `docker build` **3.76GB**; `test_chunking_unit.py` w CI

## D-78 (REV-14 lesson)

- Nagłówek tabeli szerszy niż `MAX_TABLE_CHARS` (8000) może dać chunk dłuższy niż limit.
- Pojedyncza linia >1500 znaków dzielona co 1500 bez granic słów.

## R0 ograniczenia (REV-18)

- Indeks chunków w pamięci: po restarcie procesu joby w toku → `failed`/`interrupted`; `completed` z `chunks_count>0` bez danych w indeksie → HTTP 503 `index_unavailable`.

## ING-01 — weryfikacja zakresu

| Wymaganie | Stan |
|---|---|
| POST `/v1/documents` mixed batch 202 | OK |
| Pliki `{uuid}.pdf` pod `RAGGER_DATA_DIR` | OK |
| SQLite wg `schema.sql` | OK |
| Worker poza pętlą (`asyncio.to_thread`) | OK |
| Statusy + `error_code` | OK (+ `ingest_unavailable`) |
| GET `/v1/jobs/{id}`, SSE terminal + EOF | OK (REV-16) |
| GET chunks 404/409/503 | OK |
| ING-05 idempotentny retry indeksu | OK |

## Dowód

- Backend: pytest 54 passed (bez PKO `test_chunking.py`), ruff, mypy
- Push `feat/r0-ingest` → CI PR #3