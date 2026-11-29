# Progress — r0-ingest (SH-11, ING-02, ING-03)

## Zakres

- SH-11: wolumen `ragger_data`, `RAGGER_DATA_DIR`, dokumentacja
- ING-02: `ingest_pdf`, pakiet `ragger-docling`, refaktoryzacja `bench/extract.py`
- ING-03: `structural_chunks` z wyniku ingestu, lokalny model `Chunk` (do SH-13)
- Poza zakresem: SQLite, endpointy (ING-01 po SH-13)

## Stan

- [x] Branch `feat/r0-ingest` z `origin/main`
- [x] SH-11 compose + Settings + `.env.example` + `docs/development.md`
- [x] `packages/ragger-docling` (Docling 2.154.0)
- [x] `backend/src/ragger/ingest` + testy PKO (skip bez korpusu)
- [x] Draft PR #3 → `main` (CI: backend/frontend/gitleaks OK; bench mypy — sprzed zmian)
- [x] ING-03: `chunking.py`, `chunks.py` (TODO → `ragger.contracts.Chunk`)
- [x] Testy `test_chunking.py` na 3 PDF PKO (tabele, nagłówki, strony tylko-tabelowe)
- [x] Roadmapa: ING-03 Done
- [x] Weryfikacja lint/test/mypy lokalnie (13 passed z korpusem ingest)
- [x] implementation-review ING-03 (drugi przebieg implementera, approve)

## Uwagi

- Korpus `dane/PKOBP` poza gitem; testy szukają worktree lub `~/dev/Ragger/dane/PKOBP`.
- CI backend bez grupy `ingest` — testy Docling `importorskip` / skip bez korpusu.
- Po scaleniu SH-13 (`feat/r0-search`): podmiana `ragger.ingest.Chunk` na `ragger.contracts.Chunk`.