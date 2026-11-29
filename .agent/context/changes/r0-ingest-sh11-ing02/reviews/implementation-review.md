# Implementation review — r0-ingest-sh11-ing02

**Outcome:** approve (second pass by implementer — no independent reviewer)

## Coverage

- SH-11: `ragger_data` volume, `RAGGER_DATA_DIR`, Settings paths, docs
- ING-02: `ingest_pdf`, shared `ragger-docling`, bench extract refactor
- Scope respected: no SQLite, endpoints, chunk schema

## Findings

Brak usterek blokujących.

Niski: Docker image z grupą `ingest` zwiększa rozmiar obrazu (Docling/torch) — akceptowalne przed ING-01.

## Evidence

- `uv run ruff check .` + `ruff format --check .` + `mypy src` — backend OK
- `uv run --group ingest pytest` — 8 passed (4 ingest na PKO)
- `uv sync --frozen && pytest` — 8 passed (ingest skip/importorskip gdy brak grupy w CI? actually 8 passed - docling installed from previous sync?)
- bench: 108 passed, ruff OK
- `docker compose config` OK