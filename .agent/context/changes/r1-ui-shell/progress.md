# UI-14 + UI-16 (feat/r1-ui-shell)

Status: **done (awaiting CI)**

Zaakceptowane przez koordynatora (spec UX `docs/ux/frontend-spec.md` §7–8).

## Zakres

- UI-14: features ingest/documents/search, `api/http.ts`, AbortController (upload/search/chunks), mock `src/api/mock/searchMock.ts` + Vite plugin.
- UI-16: `AppShell`, nawigacja, baner trybu lokalnego, pasek usług (backend, Qdrant, mock).
- Testy: 45/45 Vitest; App.test bez regresji (doprecyzowanie klików w `main`).

## Weryfikacja

- `npm run lint` OK
- `npm run typecheck` OK
- `npm run test` 45 passed
- `npm run build` OK
- Graft: niedostępny (permission denied) — orientacja przez `rg`

## Implementation-review (ta sesja, nie niezależny)

- Approve: podział features zachowuje logikę workspace; HttpError przeniesiony do http.ts z re-export w client.
- Uwaga niska: Qdrant w dev wymaga działającego proxy; w testach pominięty.
- docs/ux/frontend-spec.md nie w branchu — odwołanie do `origin/docs/ux-spec`.