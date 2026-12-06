# progress — search-answer-collapsible

## Status

**Ready to merge** · 2026-12-06 · https://github.com/fifmazurkiewicz/Ragger/pull/229 · SHA `933443f`

## Goal

Kolejna iteracja Search/Answer: zwijane sekcje, tabela BM25‖kNN side-by-side, leniwe treści chunków przez `GET /v1/chunks/{id}` z ACL (D-122), sort RRF/Drex, to samo w Answer gdy jest trace.

## Done

- [x] merge `origin/main` (Already up to date)
- [x] `GET /v1/chunks/{id}` + pytest ACL
- [x] UI: Dokumenty / Odpowiedź / Czasy / Ocena + localStorage
- [x] BM25‖kNN compare + disclosure + RRF/Drex sort + odrzuceni
- [x] Answer: diagnosticMode → `?debug=true` + `SearchStageTrace`
- [x] Vitest 243 ✓, docs D-122, OpenAPI
- [x] CI: frontend / backend / backend-ingest / bench / gitleaks — **pass** (run `47678192109`)

## Next

Merge przez właściciela/koordynatora (**bez auto-merge**).
