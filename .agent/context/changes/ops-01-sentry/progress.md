# OPS-01 — Sentry w backendzie

Status: implementacja + testy gotowe; draft PR `feat/r2-sentry` → `main`.
Zaakceptowane przez koordynatora: specyfikacja i plan (D-42, zasady Sentry z AGENTS.md).

## Plan / decyzje
- `ragger/monitoring.py`: `sentry-sdk` (>=2.20,<3), init tylko przy niepustym `SENTRY_DSN`; `SENTRY_ENVIRONMENT` (domyślnie `local`), `SENTRY_RELEASE`.
- Bez integracji (domyślnych i auto), tracing/profiling/replay/logi/breadcrumbs wyłączone, `include_local_variables=False`, bez źródeł, `max_request_body_size=never`.
- `before_send` przebudowuje event z allowlisty (typ wyjątku, moduł/funkcja/linia, tagi component/provider/error_code/stage, stały kod w message); błąd scrubbera → event odrzucony (fail closed).
- Przechwytywanie: handler `Exception` w API (500 `internal_error`), nieobsłużony wyjątek workera, terminalne błędy joba (`parse_failed`, `ingest_unavailable`; `invalid_pdf` pomijane jako stan produktowy), niedostępność providerów (`embedding_unavailable`→openrouter, `index_unavailable`→qdrant) — jeden event, bez treści.
- Po aktualizacji main są klienci OpenRouter/Qdrant. Hak `capture_provider_unavailable` pozostaje podpięty pod terminalny `IndexingError` ingestu; przechwytywane stany degradacji search i provisioningu nie są jeszcze emitowane do Sentry.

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
- Pierwotnie Graft niedostępny; przy aktualizacji PR #10 lokalny build i mapa main działały.
- Brak realnej weryfikacji ingestu do Sentry (zero wysyłek zgodnie z zadaniem) — przed włączeniem prawdziwego DSN powtórzyć kontrolę na rzeczywistym evencie. Brak DSN = luka gotowości produkcyjnej.
- Allowlista nie chroni przed treścią w nazwach modułów/funkcji ani w tagach przekazanych przez przyszły kod; nowe tagi wymagają dopisania do `_TAGS`.
- Kod cherry-pickowany z QA-24 (5ff5a53, 8ba0bad): helper `secret_leak.py`, redakcja logów, allowlista gitleaks.

## Aktualizacja PR #10 — 2026-11-29

- PR #13: origin/main de9bb3e jest przodkiem head 48913bd; MERGEABLE/CLEAN, CI 46314450675 success.
- Wybrano wolny PR #10; #12 zajmuje główny worktree. Osobny worktree /tmp/ragger-sentry-refresh.
- Lokalny rebase na origin/main de9bb3e; pominięte 2 commity QA-24 obecne już w main. Konflikty rozwiązane zachowując Qdrant/Search, Sentry i obie blokady sieci testów. Lock odtworzony przez uv lock (sentry-sdk 2.77.0).
- Graft build lokalny działa; odczytano mapę main. Bez nowych sygnałów ani wysyłania do usługi Sentry.
- Backend: 114 passed, 4 skipped, 19 deselected (bez Qdrant lokalnie); ruff check/format, mypy src, uv build passed. Integracje Qdrant i Docling obowiązkowo w CI.
- Trzy odziedziczone z main pliki frontendu sformatowane Prettier (ten sam błąd CI wykryty w PR #13), bez zmian zachowania.
- Niezależny review: brak blokujących usterek kodu, 43 passed/2 deselected i health 2 passed/1 skipped. Zaktualizowano dokumentację provider capture i Graft. Czeka wybór sposobu publikacji wobec wcześniejszego zakazu force push, push i końcowy CI. Bez merge do main.
