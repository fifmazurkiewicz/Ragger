# Implementation review — UI-12 (sesja agenta, nie niezależny)

## Zakres vs kontrakt

- Upload bez `target`; multipart `files[]` — zgodne z `ingest.openapi.yaml`.
- Job status przez EventSource `status`; pola `JobStatus` (bez progress/step z mocka).
- Chunki: `items`, `next_offset`, pola `path`/`kind` — zgodne.
- Search: `Accept: text/event-stream`, parser SSE, mock emituje `stage` + `result`.

## UX R0 (wybrane)

- Tryb lokalny w banerze health, `min-h-11`, `role="alert"`/`status`, wiele plików, stany puste/ładowanie/błąd, failed z `error_code`, treść przez `textContent`.

## Luki

- Brak testu RTL dla upload/SSE ingest (wymaga stubu `EventSource`).
- Pełny lejek kosztów/degraded z UX spec — poza R0 walking skeleton.

## Werdykt

**Approve** dla scalenia na `feat/r0-ui` i draft PR przy zielonym CI.