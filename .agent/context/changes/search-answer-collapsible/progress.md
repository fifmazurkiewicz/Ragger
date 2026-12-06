# progress — search-answer-collapsible

## Status

**Awaiting push/CI** · iteracja UI 2026-12-06 · PR #229 · branch `feat/search-answer-collapsible`

## Goal

Kolejna iteracja Search/Answer: zwijane sekcje, tabela BM25‖kNN side-by-side, leniwe treści chunków przez `GET /v1/chunks/{id}` z ACL (D-122), sort RRF/Drex, to samo w Answer gdy jest trace.

## Done

- [x] merge `origin/main` (Already up to date)
- [x] `GET /v1/chunks/{id}` + pytest ACL (abuse: cudza grupa, brak sesji, brak id)
- [x] UI: Dokumenty / Odpowiedź / Czasy / Ocena + localStorage
- [x] BM25‖kNN compare + disclosure + RRF/Drex sort + odrzuceni
- [x] Answer: diagnosticMode → `?debug=true` + `SearchStageTrace`
- [x] Vitest 243 ✓, docs D-122, OpenAPI, evidence
- [ ] Push + CI zielone → ready to merge (bez merge)

## Notes

Trace `?debug=true` nadal bez treści (IDX-07); treść tylko przez D-122.
