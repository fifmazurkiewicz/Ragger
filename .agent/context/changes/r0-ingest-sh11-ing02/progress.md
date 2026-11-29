# Progress — r0-ingest-sh11-ing02

## Zakres

- SH-11: wolumen `ragger_data`, `RAGGER_DATA_DIR`, dokumentacja
- ING-02: `ingest_pdf`, pakiet `ragger-docling`, refaktoryzacja `bench/extract.py`
- Poza zakresem: SQLite, endpointy, chunk schema (SH-13 / ING-01)

## Stan

- [x] Branch `feat/r0-ingest` z `origin/main`
- [x] SH-11 compose + Settings + `.env.example` + `docs/development.md`
- [x] `packages/ragger-docling` (Docling 2.154.0)
- [x] `backend/src/ragger/ingest` + testy PKO (skip bez korpusu)
- [x] Roadmapa: wykonawcy cursor, SH-11/ING-02 Done
- [ ] Weryfikacja lint/test/mypy
- [ ] Commit + push `feat/r0-ingest`
- [ ] implementation-review

## Uwagi

- Korpus `dane/PKOBP` poza gitem; testy szukają worktree lub `~/dev/Ragger/dane/PKOBP`.
- CI backend bez grupy `ingest` — testy Docling `importorskip` / skip bez korpusu.