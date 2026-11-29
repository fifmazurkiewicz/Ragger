# Review decisions — r0-ingest-sh11-ing02

Kanoniczny rekord dyspozycji (koordynator: REV-01…05,07…08 Fix now; REV-06 → ING-01 w `progress.md`).

## REV-01 — OCR domyślnie włączone mimo D-24

- Finding: `independent-review.md#REV-01`
- Severity: major
- Impact: correctness/operations
- Decision: Fix now
- Owner: cursor; właściciel: Filip
- Rationale: `PdfPipelineOptions(do_ocr=ocr)` + `convert_pdf(..., ocr=False)` domyślnie
- Status: verified
- Follow-up: `packages/ragger-docling/convert.py`
- Evidence: `tests/test_ragger_docling_options.py` (mock `do_ocr`); 2026-11-29 lokalnie
- Re-evaluation trigger: —

## REV-02 — Brak root `.dockerignore` przy kontekście repo

- Finding: `independent-review.md#REV-02`
- Severity: major
- Impact: security/operations
- Decision: Fix now
- Owner: cursor; właściciel: Filip
- Rationale: root `.dockerignore`
- Status: verified
- Follow-up: `.dockerignore`
- Evidence: plik w repo; 2026-11-29
- Re-evaluation trigger: —

## REV-03 — Obraz Docker: CUDA torch, HF cache, warstwy

- Finding: `independent-review.md#REV-03`
- Severity: major
- Impact: operations
- Decision: Fix now
- Owner: cursor; właściciel: Filip
- Rationale: torch CPU index, warstwy Dockerfile, `HF_HOME` w Compose
- Status: verified
- Follow-up: —
- Evidence: `docker build -f backend/Dockerfile` OrbStack 2026-11-29, obraz **3.76GB** (CPU torch + Docling); `uv.lock` bez `nvidia-*`
- Re-evaluation trigger: —

## REV-04 — `docling_pages` inny kształt niż stary extract

- Finding: `independent-review.md#REV-04`
- Severity: major
- Impact: correctness
- Decision: Fix now
- Owner: cursor; właściciel: Filip
- Rationale: `pages.get(n, "")` dla `1..page_count`
- Status: verified
- Follow-up: `bench/src/ragger_bench/extract.py`
- Evidence: bench mypy OK; 108 passed bench pytest; 2026-11-29
- Re-evaluation trigger: —

## REV-05 — Testy ingest nie w CI

- Finding: `independent-review.md#REV-05`
- Severity: major
- Impact: correctness
- Decision: Fix now
- Owner: cursor; właściciel: Filip
- Rationale: fixture PDF + job `backend-ingest`
- Status: verified
- Follow-up: `.github/workflows/ci.yml`, `tests/test_ingest_docling_ci.py`
- Evidence: 6 passed ingest CI tests lokalnie; 2026-11-29
- Re-evaluation trigger: —

## REV-06 — `ensure_data_dirs`, UUID plików, non-root (ING-01)

- Finding: `independent-review.md#REV-06`
- Severity: major (ING-01)
- Impact: security
- Decision: Record as lesson → wymaganie ING-01
- Owner: Filip
- Rationale: Koordynator — zapis w `progress.md`
- Status: accepted
- Follow-up: ING-01
- Evidence: `progress.md` sekcja ING-01
- Re-evaluation trigger: start ING-01

## REV-07 — Sync ingest blokuje event loop; tabele bez strony

- Finding: `independent-review.md#REV-07`
- Severity: minor
- Impact: correctness/latency
- Decision: Fix now
- Owner: cursor; właściciel: Filip
- Rationale: docstring; `page >= 1` w `ingest_pdf`
- Status: verified
- Follow-up: `backend/src/ragger/ingest/docling.py`
- Evidence: testy ingest; 2026-11-29
- Re-evaluation trigger: —

## REV-08 — Drobne: dokumentacja CI bez ingest

- Finding: `independent-review.md#REV-08`
- Severity: minor
- Impact: hygiene
- Decision: Fix now
- Owner: cursor; właściciel: Filip
- Rationale: `docs/development.md` — job `backend-ingest`
- Status: verified
- Follow-up: dokumentacja
- Evidence: `docs/development.md`; 2026-11-29
- Re-evaluation trigger: —

## REV-09 … REV-15 (review 2)

Kanoniczny zapis: `reviews/review-decisions.md` w korzeniu repo (2026-11-29, koordynator Fix now / lesson / accepted risk).