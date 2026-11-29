# UI-15 — klient SSE

Zaakceptowane przez koordynatora (spec `origin/docs/ux-spec:docs/ux/frontend-spec.md` §4.2, kontrakty SH-13).

## Zakres

1. Rozszerzyć `api/sse.ts`: `id` w ramce, stałe backoff, `sleep` z `AbortSignal`.
2. Zastąpić `EventSource` w `watchJobEvents` przez `fetch` + `readSseFrames`; bez `Last-Event-ID` (ingest snapshot).
3. Backoff 1→2→4→8 s + jitter, max 5 prób → polling `GET /v1/jobs/{id}` (backoff do 5 s).
4. `searchDocuments`: ten sam parser (już fetch); bez zmiany kontraktu błędu `event: error`.
5. Testy: parser (id, brzegi), `client.test` (fetch SSE ingest), `App.test` bez MockEventSource.
6. `docs/roadmap.md` UI-15 Done; odświeżyć kanban.

## Poza zakresem

- Wznawianie POST search JSON fallback (pełny retry użytkownika).
- Zdarzenia `job.step` z propozycji UX (R0 nadal `event: status`).