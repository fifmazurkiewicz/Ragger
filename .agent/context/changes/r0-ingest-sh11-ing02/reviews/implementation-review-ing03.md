# Implementation review — ING-03 (po review 2)

**Reviewer:** bieżąca sesja (jawny drugi przebieg po `independent-review-2.md`)

**Verdict:** approve po poprawkach REV-09…13, 15

## Zakres

- `structural_chunks` importuje `ragger.contracts.chunks.Chunk`
- `tables_markdown` z `page_end`; dopasowanie tabel po ordinal markdown ↔ `ingest_pdf`
- Testy jednostkowe w CI (`test_chunking_unit.py`)

## Findings

| ID | Disposition |
|----|-------------|
| REV-09…13, 15 | Fix now — zrealizowane |
| REV-14 | lesson (miękki limit nagłówka tabeli) |

## Dowód

- `uv run pytest` 53 passed (backend, z korpusem PKO)
- `uv run ruff check/format`, `mypy src`
- `docker build -f backend/Dockerfile` → 3.76GB (OrbStack, CPU torch)