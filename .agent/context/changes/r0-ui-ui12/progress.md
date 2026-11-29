# UI-12 — widok R0 na prawdziwym API ingestu

Status: w trakcie finalizacji (2026-11-29).
Zaakceptowane przez koordynatora: plan, spec SH-13/ING-01, UX R0 z `origin/docs/ux-spec:docs/ux/frontend-spec.md`.

## Cel

- Merge `origin/feat/r0-ingest` → `feat/r0-ui` (bez rebase/force).
- Ingest: `POST /v1/documents`, SSE `GET /v1/jobs/{id}/events`, chunki z paginacją.
- Search: strumień SSE przez `fetch`; mock Vite tylko dla `POST /v1/search` (`VITE_MOCK_API`).

## Postęp

- [x] Merge ingest + kontrakty SH-13 na `feat/r0-ui`
- [x] Klient API: typy OpenAPI, SSE search/parser, EventSource ingest
- [x] Mock search (SSE stage/result); proxy `/v1` dla ingestu
- [x] UI: wiele PDF, queued/rejected, failed + `error_code`, stany ładowanie/puste/błąd, `textContent` dla treści
- [x] Testy Vitest (8), eslint, build frontend
- [x] implementation-review (sesja agenta — `reviews/implementation-review.md`)
- [ ] push + draft PR + zielone CI

## Weryfikacja

```text
frontend: npm test, npm run lint, npm run build — PASS (lokalnie 2026-11-29)
```

## Ryzyka / luki

- API-11 niegotowe — search pozostaje na mocku domyślnie.
- E2E z prawdziwym backendem w CI: wymaga uruchomionego stacku (poza zakresem tego commitu).