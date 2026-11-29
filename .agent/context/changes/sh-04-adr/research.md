# Research — sh-04-adr: zgodność skeletonu z ADR 0001

Dyspozycje (2026-11-29): #1 zamknięte — `/health` to wyjątek operacyjny, dopisany w ADR; #2 → SH-11 (R0);
#3 → ING-01 (R0); #4 → OPS-01 (R2); #5 → API-11 (R0) i API-01 (R3); #6 zamknięte (oba na 3.12);
#7 → SH-12 (R0; Docker przez OrbStack, Qdrant już działa); #8 zamknięte (nit, ujednolicenie przy SH-06);
#9 zgodne.

Skeleton ragger-codex (`feat/skeleton` 8219623, scalony do `feat/golden-set-v1`)
traktujemy jako implementację zgodną z ADR. Poniżej tylko rozbieżności — **bez
przepisywania** (decyzja koordynatora 2026-11-29). Każda ma właściciela w roadmapie.

| # | ADR 0001 mówi | Skeleton ma | Waga | Gdzie rozstrzygnąć |
|---|---|---|---|---|
| 1 | Wszystkie ścieżki API pod `/v1` | `GET /health` bez prefiksu | niska — health to endpoint operacyjny, nie API produktu; proponuję zapisać wyjątek w ADR | akceptacja ADR |
| 2 | Pliki PDF i SQLite na wolumenie (trwały stan poza dyskiem kontenera) | backend w compose bez wolumenu danych | średnia, gdy pojawi się upload | R0: ING-01 dodaje wolumen `ragger_data` |
| 3 | SQLite na metadane | brak warstwy danych | oczekiwane (poza zakresem SH-05) | R0: ING-01 |
| 4 | Sentry dla błędów | `SENTRY_DSN` w Settings, bez inicjalizacji SDK | oczekiwane; AGENTS.md wymaga Sentry przed produkcją | R2: OPS-01 |
| 5 | Test kontraktu porównuje OpenAPI z FastAPI z `docs/api/search.openapi.yaml` | brak (nie ma jeszcze `/v1/search`) | oczekiwane | R0: API-11 (roboczy), R3: API-01 (test kontraktu) |
| 6 | Python 3.12 | backend `>=3.12,<3.13`, bench `>=3.12` | niska — spójne na 3.12; ujednolicić przy wspólnym CI | dowolny przyrost |
| 7 | Uruchamianie przez docker-compose | `docker compose up` niesprawdzony (Docker nie był dostępny) | średnia — kryterium SH-07 | R0: uruchomić compose przed UI-12 |
| 8 | Ruff + mypy strict | backend: ruff `E,F,I,UP,B`, mypy strict; bench: szerszy zestaw ruff | niska | do decyzji przy SH-06 |
| 9 | Frontend w compose | Vite dev server (nie build produkcyjny) | zgodne z D-16/D-17 (lokalna pokazówka) | — |

Zgodne: FastAPI + uv + src layout, React + Vite + Tailwind, Qdrant przypięty
(v1.16.3) z wolumenem i portami tylko na 127.0.0.1, sekrety jako `SecretStr`,
brak modeli lokalnych, `.env.example` bez wartości.
