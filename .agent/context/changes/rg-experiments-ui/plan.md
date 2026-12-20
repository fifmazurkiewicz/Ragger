# RG-experiments-ui — ekran wyników eksperymentów

Karta: RG-experiments-ui. Spec: `docs/eval/experiments-lab.md` §7–§9.
Gałąź: `feat/rg-experiments-ui` od lokalnego `feat/rg-experiments-runner` (`b6ae8d5`); `origin/feat/rg-experiments-runner` nie istnieje.

## Zakres

- Zakładka „Laboratorium”: wczytanie pliku `experiment-run.v1`, błąd nieznanego schematu.
- Podgląd planu (siatka OAT, liczba konfiguracji, szacunek kosztu jak `ragger-bench lab --dry-run`).
- Potwierdzenie kwoty przez człowieka; UI nie startuje płatnego przebiegu — po zgodzie pokazuje CLI.
- Tabela, Pareto jakość vs p95, mapa ciepła chunk × top_k, `by_kind`, `reliable=false` bez etykiety zwycięstwa.
- Drill-down przypadku: ranga dowodu, `degraded`/`error_code`, treść przez `GET /v1/chunks/{id}`.

## Poza zakresem

- HTTP start runnera, pełne płatne przebiegi, UI-06 (werdykt benchmarku).
- Raporty `bench/reports/lab/*.json` z worktree claude.

## Ryzyka

Patrz wiersze RG-experiments-ui w `docs/testing-strategy.md`. Oceny nieobniżone; właściciel nie potwierdził jeszcze tej dopiski.
