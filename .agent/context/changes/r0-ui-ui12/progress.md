# UI-12 — widok R0 na prawdziwym API ingestu

Status: poprawki po independent-review (2026-11-29).
Zaakceptowane przez koordynatora: plan, spec SH-13/ING-01, UX R0, dyspozycje REV-01..REV-13 Fix now.

## Cel

- Merge `origin/feat/r0-ingest` → `feat/r0-ui` (bez rebase/force).
- Ingest: `POST /v1/documents`, SSE `GET /v1/jobs/{id}/events`, chunki z paginacją.
- Search: SSE przez `fetch`; mock Vite **opt-in** (`VITE_MOCK_API=1`) z banerem.

## Postęp

- [x] Merge ingest + kontrakty SH-13 na `feat/r0-ui`
- [x] Klient API: typy OpenAPI, SSE search/parser, EventSource ingest
- [x] Mock search (SSE); proxy `/v1` dla ingestu; compose bez mocka
- [x] UI: upload, ingest SSE, chunki, search, a11y REV-05/06/07
- [x] Poprawki REV-01..REV-13 (independent-review)
- [x] `reviews/independent-review.md`, `review-decisions.md`
- [x] Testy Vitest 36, eslint, build frontend
- [x] implementation-review (drugi przebieg — `reviews/implementation-review.md`)
- [x] push + zielone CI na PR #5 (run 46291656630)
- [x] Raport `reviews/verification.md` (approve warunkowo) — luki 1–5
- [x] Test scope/doc_ids, vite+compose mock, CONNECTING limit, wyścig chunków, `loadChunks` poza updaterem
- [x] `review-decisions.md`: REV-11/13 `fixed, verification gap`; pozostałe z dopiskiem dowodu

## Weryfikacja

```text
frontend: npm test, npm run lint, npm run typecheck, npm run build — PASS (po lukach verification)
```

## Ryzyka / luki

- API-11 niegotowe — search bez mocka: komunikat API-11 / 404.
- E2E z backendem w CI: poza zakresem tego commitu.
- REV-13: nadal bez testów AbortError search, HTTP 403/406/429, wielokrotnego uploadu, `next_offset`.