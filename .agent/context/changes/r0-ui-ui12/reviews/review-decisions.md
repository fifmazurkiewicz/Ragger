# UI-12 — dyspozycje z independent-review (2026-11-29)

Źródło: `reviews/independent-review.md`. Owner: cursor (koordynator = właściciel).

## REV-01 — mock search domyślnie w docker-compose

- Finding: `independent-review.md#REV-01`
- Severity: critical
- Impact: correctness, user trust
- Decision: Fix now
- Owner: cursor
- Rationale: Mock opt-in (`VITE_MOCK_API=1`), compose `VITE_MOCK_API=0`, baner i nagłówek `X-Mock`.
- Status: verified
- Follow-up: `frontend/vite.config.ts`, `docker-compose.yml`, `App.tsx`
- Evidence: `vite.config.test.ts`, mock header test w `App.test.tsx`
- Re-evaluation trigger: —

## REV-02 — EventSource reconnect po error/EOF

- Finding: `independent-review.md#REV-02`
- Severity: high
- Impact: correctness, operations
- Decision: Fix now
- Owner: cursor
- Rationale: Zamykanie źródła po `error` (MessageEvent), błąd wiersza, CLOSED/CONNECTING.
- Status: verified
- Follow-up: `frontend/src/api/client.ts`, `App.tsx`
- Evidence: `client.test.ts`, `App.test.tsx` (SSE ingest)
- Re-evaluation trigger: —

## REV-03 — wyścigi chunków i fałszywy 409

- Finding: `independent-review.md#REV-03`
- Severity: high
- Impact: user, correctness
- Decision: Fix now
- Owner: cursor
- Rationale: Bez `loadChunks` przed `completed`; 409 jako status; `requestId` + AbortController.
- Status: verified
- Follow-up: `App.tsx`, `getDocumentChunks(signal)`
- Evidence: upload test bez „jeszcze gotowy"; `client.test.ts` 409
- Re-evaluation trigger: —

## REV-04 — scope search bez komunikatu

- Finding: `independent-review.md#REV-04`
- Severity: high
- Impact: user
- Decision: Fix now
- Owner: cursor
- Rationale: Checkbox „Szukaj tylko w …", domyślnie cały indeks.
- Status: verified
- Follow-up: `App.tsx`
- Evidence: UI + logika scope w `onSearch`
- Re-evaluation trigger: —

## REV-05 — brak etykiety pola wyszukiwania

- Finding: `independent-review.md#REV-05`
- Severity: high
- Impact: user (a11y)
- Decision: Fix now
- Owner: cursor
- Rationale: Widoczny `<label htmlFor>`.
- Status: verified
- Follow-up: `App.tsx`
- Evidence: RTL struktura label+input
- Re-evaluation trigger: —

## REV-06 — alert wewnątrz button ingest

- Finding: `independent-review.md#REV-06`
- Severity: high
- Impact: user (a11y)
- Decision: Fix now
- Owner: cursor
- Rationale: Status poza przyciskiem; osobny „Pokaż chunki"; `aria-live` na panelu.
- Status: verified
- Follow-up: `IngestStatusPanel` w `App.tsx`
- Evidence: struktura DOM w testach ingest
- Re-evaluation trigger: —

## REV-07 — fokus, kontrast, reduced-motion

- Finding: `independent-review.md#REV-07`
- Severity: low
- Impact: user (a11y)
- Decision: Fix now
- Owner: cursor
- Rationale: Małe poprawki klas Tailwind + `motion-reduce` + ogłoszenia wyników.
- Status: verified
- Follow-up: `App.tsx`
- Evidence: wizualna weryfikacja klas; brak regresji lint
- Re-evaluation trigger: —

## REV-08 — SearchResponse / błędy search

- Finding: `independent-review.md#REV-08`
- Severity: high
- Impact: correctness, user
- Decision: Fix now
- Owner: cursor
- Rationale: `message`, `degraded`, `trace_id`, `describeSearchHttpError`, parse ramek.
- Status: verified
- Follow-up: `client.ts`, `App.tsx`
- Evidence: `client.test.ts`, `App.test.tsx` (404, abstain, degraded)
- Re-evaluation trigger: —

## REV-09 — parser SSE brzegi

- Finding: `independent-review.md#REV-09`
- Severity: low
- Impact: correctness
- Decision: Fix now
- Owner: cursor
- Rationale: CRLF, multi `data:`, flush EOF.
- Status: verified
- Follow-up: `sse.ts`
- Evidence: rozszerzone `sse.test.ts`
- Re-evaluation trigger: —

## REV-10 — fetchHealth bez signal

- Finding: `independent-review.md#REV-10`
- Severity: low
- Impact: operations
- Decision: Fix now
- Owner: cursor
- Rationale: `fetchHealth(controller.signal)` w `App.tsx`.
- Status: verified
- Follow-up: `client.ts`, `App.tsx`
- Evidence: health tests RTL
- Re-evaluation trigger: —

## REV-11 — formularz uploadu

- Finding: `independent-review.md#REV-11`
- Severity: low
- Impact: correctness
- Decision: Fix now
- Owner: cursor
- Rationale: reset input, unsubscribe poprzednich jobów, klucze rejected.
- Status: verified
- Follow-up: `App.tsx`
- Evidence: upload RTL + SSE tests
- Re-evaluation trigger: —

## REV-12 — PlainText

- Finding: `independent-review.md#REV-12`
- Severity: low
- Impact: maintainability
- Decision: Fix now
- Owner: cursor
- Rationale: Zwykły `<p>` + `whitespace-pre-wrap`.
- Status: verified
- Follow-up: `App.tsx`
- Evidence: XSS test RTL
- Re-evaluation trigger: —

## REV-13 — brak testów upload/SSE/search

- Finding: `independent-review.md#REV-13`
- Severity: high
- Impact: plan fidelity
- Decision: Fix now
- Owner: cursor
- Rationale: 32 testy Vitest (upload, SSE, 409, search errors, parser, mock gating).
- Status: verified
- Follow-up: `App.test.tsx`, `client.test.ts`, `sse.test.ts`, `vite.config.test.ts`
- Evidence: `npm test` 32/32
- Re-evaluation trigger: —

## REV-14 — dokumentacja / diagram

- Finding: `independent-review.md#REV-14`
- Severity: low
- Impact: plan fidelity
- Decision: Skip
- Owner: koordynator (właściciel)
- Rationale: `docs/architecture/r0-target.html` pokrywa przepływ; osobny diagram poza zakresem tego commitu.
- Status: accepted
- Follow-up: aktualizacja roadmap + README; UI-12 pozostaje In progress do API-11
- Evidence: `docs/roadmap.md`, `frontend/README.md`
- Re-evaluation trigger: materialna zmiana przepływu UI poza R0