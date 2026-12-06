# progress — ui05-langfuse-trace-link

## Cel

R2 wycinek UI-05: w zakładkach Search i Answer link do trace'u Langfuse
na podstawie `trace_id` / `X-Trace-Id` (host z konfiguracji frontendu;
bez linku gdy brak konfiguracji). Bez zmian w backendzie (QA-01 równolegle).

## Ustalenia

- `TraceIdLine` + `langfuseTraceUrl` już na `main` (#65 / #112).
- Luka: lokalny Vite nie czytał root `.env` ani nie mapował `LANGFUSE_*` →
  `VITE_*` (Compose już mapował) — link często niewidoczny mimo działającego
  backendowego Langfuse.

## Status

- 2026-12-06: branch `feat/ui05-langfuse-trace-link` od `origin/main`.
- Wiring: `envDir` = root + `applyLangfuseViteEnv` (mirror jak Compose).
- UX: etykieta linku „Otwórz w Langfuse”; testy App Search/Answer + unit mirror.
- Roadmapa UI-05 zaktualizowana (Done, z notą R2 wycinek).
- PR #223 · SHA `33a0e04`.
