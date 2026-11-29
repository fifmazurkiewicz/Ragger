# Plan — QA-08 (werdykt per etap vs baseline)

**Zaakceptowane przez koordynatora** (2026-11-29).

## Cel

`ragger-bench compare`: porównanie raportu bieżącego z baseline (plik `bench/baseline/report.json` lub ścieżka), werdykt better/same/worse per etap i metryka (tolerancje z `bench/baseline/tolerances.yaml`), lista case'ów dobrze→źle, regresja przy ≥3 case'ach (D-38). Raport md/json. Flaga `--ci` → kod wyjścia 1 przy regresji (pod QA-17).

## Zakres

- `compare.py`, CLI `compare`, testy syntetyczne, baseline tolerances, README bench.

## Poza zakresem

- Pobieranie baseline z GHA artefaktów, integracja z backend `ragger bench`, UI (UI-06).