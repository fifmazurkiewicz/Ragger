# evidence — rg-experiments-ui

## TDD

- Czerwony: `npx vitest run src/features/lab` — brak modułów (4 suite fail).
- Zielony: po pierwszej implementacji 39 testów lab+App; po poprawkach review 43 testy lab+App.
- Celowe zepsucie: werdykt bez sprawdzenia `reliable` → test „does not treat reliable=false as a win” FAIL (`niewiarygodnelepsze`). Przywrócone.

## Lokalne bramki (frontend/)

- `npm run format:check` OK
- `npm run lint` OK
- `npm run typecheck` OK
- `npm test` 69 files, 281 tests passed
- `npm run build` OK

## Bench po failu CI PR 268

- Przyczyna: `bench/tests/test_lab.py` bez adnotacji przy `mypy` strict (26 błędów). Ten sam fail na PR 262.
- Po poprawce: `uv run ruff check .` OK, `uv run ruff format --check .` OK, `uv run mypy` Success (47 plików), `uv run pytest -q` 298 passed, 1 skipped.

## Regresje

| Test | Zachowanie | Regresja |
|---|---|---|
| parseExperimentRun unknown schema | odrzuca v2 z czytelnym błędem | UI rysuje nieznany schemat |
| LabPage unknown schema | alert, brak tabeli | wyniki z v2 |
| LabPage reliable=false | niewiarygodne, bez lepsze/gorsze | szum pokazany jako zwycięstwo |
| LabPage cost confirm | limit blokuje, CLI dopiero po zgodzie, fetch nie wołany | płatny start z UI |
| LabPage drill-down | GET /v1/chunks/chunk-small | treść bez ACL API |
| planLabConfigs | 9 konfiguracji OAT | zła siatka kosztu |
| paretoFrontIds | dominated wypada z frontu | zły kompromis jakość/czas |

## Luki

- Brak smoke w przeglądarce na żywym stosie (porty współdzielone nietknięte).
- Graft MCP niedostępny; użyty lokalny `graft build` i odczyty plików.
- `origin/feat/rg-experiments-runner` nie istnieje; gałąź od lokalnego `b6ae8d5`.
