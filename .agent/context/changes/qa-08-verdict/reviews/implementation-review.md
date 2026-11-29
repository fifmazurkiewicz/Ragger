# Implementation review — QA-08

Reviewer: bieżąca sesja agenta (nie niezależny).

## Verdict: akceptowalne do merge z zastrzeżeniem baseline

## Checks

| Obszar | Status | Uwagi |
|---|---|---|
| D-38 case threshold | OK | Test `test_compare_three_case_regressions_triggers_d38` |
| Tolerancje | OK | YAML + default 2pp |
| CLI `--ci` | OK | Exit 1 przy `regression=True` |
| Typy / lint | OK | mypy strict, ruff |

## Gap

- `bench/baseline/report.json` nie dodany (wymaga realnego `run` na golden v1) — dokumentowane w README.