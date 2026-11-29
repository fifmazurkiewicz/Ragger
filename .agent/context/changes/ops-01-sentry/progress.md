# OPS-01 — Sentry w backendzie

Status: implementacja + testy gotowe; draft PR `feat/r2-sentry` → `main`.
Zaakceptowane przez koordynatora: specyfikacja i plan (D-42, zasady Sentry z AGENTS.md).

## Plan / decyzje
- `ragger/monitoring.py`: `sentry-sdk` (>=2.20,<3), init tylko przy niepustym `SENTRY_DSN`; `SENTRY_ENVIRONMENT` (domyślnie `local`), `SENTRY_RELEASE`.
- Bez integracji (domyślnych i auto), tracing/profiling/replay/logi/breadcrumbs wyłączone, `include_local_variables=False`, bez źródeł, `max_request_body_size=never`.
- `before_send` przebudowuje event z allowlisty (typ wyjątku, moduł/funkcja/linia, tagi component/provider/error_code/stage, stały kod w message); błąd scrubbera → event odrzucony (fail closed).
- Przechwytywanie: handler `Exception` w API (500 `internal_error`), nieobsłużony wyjątek workera, terminalne błędy joba (`parse_failed`, `ingest_unavailable`; `invalid_pdf` pomijane jako stan produktowy), niedostępność providerów (`embedding_unavailable`→openrouter, `index_unavailable`→qdrant) — jeden event, bez treści.
- Klientów OpenRouter/Qdrant jeszcze nie ma (indeks w pamięci); hak `capture_provider_unavailable` jest podpięty pod `IndexingError` i będzie używany przez przyszłe klienty (IDX/API).

## Scenariusze ryzyka (do potwierdzenia przez właściciela)
| Scenariusz | Wpływ | Prawdop. | Źródło | Test |
|---|---|---|---|---|
| Treść zapytania/dokumentu lub ścieżka użytkownika trafia do Sentry (publiczny wyciek) | wysoki | średnie | AGENTS.md, D-42 | `test_unexpected_api_error_event_has_no_content`, `test_job_events_have_no_content` |
| Klucz/DSN w evencie (abuse: sekret w komunikacie wyjątku) | wysoki | średnie | QA-24, D-116 | te same + `assert_no_leak` |
| Brak DSN włącza telemetrię / test wysyła do Sentry | wysoki | niskie | AGENTS.md | `test_disabled_without_dsn`, `conftest._no_sentry_network` |
| Awaria Sentry psuje request/job | średni | niskie | AGENTS.md | capture owinięte w try/except (bez osobnego testu — smoke) |
| Zła konfiguracja release/environment | niski | średnie | AGENTS.md | `test_release_and_environment_come_from_settings` |

## Weryfikacja
- backend: `uv run pytest` 63 passed, 4 skipped; `ruff check/format`, `mypy src` — OK.
- Test „czerwony” bez scrubbera: z `before_send=None` testy zdarzeń padają.
- Zero realnych wysyłek: autouse `conftest` podmienia transport na odrzucający; testy zdarzeń — transport przechwytujący.

## Ograniczenia
- Graft niedostępny (`permission denied`); użyto `rg`.
- Brak realnej weryfikacji ingestu do Sentry (zero wysyłek zgodnie z zadaniem) — przed włączeniem prawdziwego DSN powtórzyć kontrolę na rzeczywistym evencie. Brak DSN = luka gotowości produkcyjnej.
- Allowlista nie chroni przed treścią w nazwach modułów/funkcji ani w tagach przekazanych przez przyszły kod; nowe tagi wymagają dopisania do `_TAGS`.
- Kod cherry-pickowany z QA-24 (5ff5a53, 8ba0bad): helper `secret_leak.py`, redakcja logów, allowlista gitleaks.
