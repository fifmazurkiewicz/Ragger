# UI-15 — klient SSE

Status: **done (CI pending)**

Zaakceptowane przez koordynatora.

## Zrobione

- `api/sse.ts`: ramki z `id`, backoff 1–8 s + jitter, `sleep` z abortem, eksport `parseSseBlock`.
- `watchJobEvents`: `fetch` GET `/events` + parser; max 5 reconnect → polling `GET /v1/jobs/{id}`; `AbortController`; bez `Last-Event-ID`.
- `searchDocuments`: bez zmian API (już fetch + `readSseFrames`, `event: error` → `HttpError`).
- Testy: 49/49 Vitest (parser + client + App RTL bez `EventSource`).
- `docs/roadmap.md` UI-15 Done; kanban odświeżony.

## Weryfikacja

- lint OK, typecheck OK, build OK
- Graft: brak indeksu w worktree

## Implementation-review (ta sesja, nie niezależny)

- Approve: zgodność z `ingest.openapi.yaml` / `r0-contracts.md` (snapshot, brak Last-Event-ID).
- Uwaga niska: JSON fallback search po awarii SSE — osobny retry użytkownika (spec).