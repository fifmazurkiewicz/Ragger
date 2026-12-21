# Badanie

- PR #236 dostarczył stabilne UUID elementów datasetu, synchronizację
  `golden-v1` i publikację eksperymentu przez OTLP/HTTP.
- `bench/golden/golden-smoke-1pct.yaml` zawiera dokładnie jeden zaakceptowany
  przypadek obecny w golden-v1.
- `bench/reports/qa08-baseline-smoke-1pct.json` jest kanonicznym baseline tego
  przypadku; `ragger-bench compare` odrzuca inny golden, case albo `top_k`.
- 2026-12-19 sprawdzenie obecności zmiennych przez `uv run --env-file ../.env`
  wykazało brak obu kluczy Langfuse. Nie odczytano ani nie wypisano wartości.
- Graft był niedostępny: lokalny plik wykonywalny zwrócił `Permission denied`.
  Orientację wykonano ukierunkowanym odczytem dokumentacji i kodu.
