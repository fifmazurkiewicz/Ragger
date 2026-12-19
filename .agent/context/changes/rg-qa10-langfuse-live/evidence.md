# Dowody

- Launcher używa `uv run --env-file ../.env`, jednego przypadku
  `golden-smoke-1pct` i obowiązkowego `ragger-bench compare` z baseline QA-08.
- Brak kluczy Langfuse jest odnotowany w `research.md`; nie jest zaliczeniem
  live acceptance.

## Weryfikacja lokalna

- `bash -n ../scripts/run-langfuse-smoke.sh`: PASS.
- `pytest tests/test_experiments.py tests/test_compare.py -q`: 18 passed.
- `ruff check .`: PASS.
- `mypy`: PASS (43 pliki źródłowe).
- Pełny `pytest -q`: 280 passed, 1 skipped. Pierwsze uruchomienie w sandboxie
  nie mogło bindować losowych portów loopback; identyczny pakiet poza sandboxem
  przeszedł. Brak połączeń z usługami zewnętrznymi.
- Launcher bez kluczy: oczekiwane zatrzymanie na `ragger-bench sync` przed
  ingestem (`Ustaw LANGFUSE_PUBLIC_KEY i LANGFUSE_SECRET_KEY`).
- `python3 scripts/render_roadmap_kanban.py`: PASS.

## Regresje chronione testami

| Test | Zachowanie | Regresja | Zmiana, która go czerwieni |
|---|---|---|---|
| `test_repeated_sync_and_run_share_one_item_per_case` | case ma stabilny UUID | duplikaty datasetu po ponowieniu | losowe UUID albo zmiana namespace |
| `test_sync_and_two_runs_link_trace_to_same_remote_item` | dwa eksperymenty wskazują ten sam item i własne trace | pomieszane/zdublowane case'y | inny item ID w sync i linkowaniu |
| `test_partial_credentials_fail_before_requests` | częściowe klucze kończą pracę bez requestu | wysyłka do niezamierzonego projektu lub ingest bez telemetryki | dopuszczenie jednego klucza |
| pakiet `test_compare.py` | tylko porównywalny 1-case smoke może przejść | fałszywy PASS dla innego case'a/metryk | pominięcie walidacji golden/case/top_k |
