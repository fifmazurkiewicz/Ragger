# Progress — r0-ingest (SH-11, ING-02, ING-03)

## Zakres

- SH-11: wolumen `ragger_data`, `RAGGER_DATA_DIR`, dokumentacja
- ING-02: `ingest_pdf`, pakiet `ragger-docling`, refaktoryzacja `bench/extract.py`
- ING-03: `structural_chunks`, `ragger.contracts.Chunk` (po scaleniu SH-13)
- Poza zakresem: SQLite, endpointy (ING-01 po SH-13)

## Niezależny review (8a68ad1) — dyspozycja

- [x] REV-01…05, REV-07…08: Fix now → `reviews/review-decisions.md`
- [x] REV-06: wymaganie ING-01 (poniżej), bez kodu w tym przyroście
- [x] Scalenie `origin/feat/r0-search` (SH-13 kontrakty)
- [x] Usunięto lokalny `ingest/chunks.py` → `ragger.contracts.chunks.Chunk`
- [x] Bench mypy (`docling_pages` → `dict[int, str]`)
- [ ] Dowód `docker build` + rozmiar obrazu (OrbStack niedostępny lokalnie — czeka na CI/właściciela)

## Wymaganie ING-01 (REV-06)

- `ensure_data_dirs()` tworzy `pdfs/` i `sqlite/` pod `RAGGER_DATA_DIR`
- Zapis plików jako `{uuid}.pdf`, oryginalna nazwa tylko w SQLite
- Walidacja: resolved path musi pozostać pod `ragger_data_dir` (brak `..` w ścieżce)
- Obraz: non-root `USER` + `chown` na `/data`
- `.env.example`: native dev ≠ `/data` (już doprecyzowane)

## Stan

- [x] Branch `feat/r0-ingest` + merge SH-13
- [x] Poprawki REV-01…05,07…08 (kod + job `backend-ingest` w CI)
- [x] Testy lokalne: bench 108 passed, backend 37 passed (w tym 6 ingest CI, korpus PKO)
- [x] Lint/mypy: bench + backend (bez grupy ingest na domyślnym sync)
- [x] Push + zielone CI PR #3 (run 46237434288); SH-11 / ING-02 / ING-03 → Done w roadmapie

## Uwagi

- Korpus `dane/PKOBP` poza gitem; testy integracyjne PKO skip bez korpusu (lokalnie z korpusem).
- REV-04: re-extract wielostronicowych PDF na korpusie właściciela — do wykonania przy następnym `bench extract --force` (kształt cache przywrócony).