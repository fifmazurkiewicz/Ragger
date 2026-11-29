# Faza A — smoke `/v1/search` (agent, nie pełny QA-22)

Decyzja właściciela (2026-11-30): agenci **nie** uruchamiają pełnego `golden-v1` ani pełnego ingestu korpusu. Pełny benchmark QA-22 robi właściciel ręcznie.

## Zakres agenta

1. Backend healthy (`GET /health` → `{"status":"ok"}`).
2. `scripts/smoke_search.sh` — jeden `POST /v1/search` (JSON) i jeden (SSE) z `include_stages` w odpowiedzi.
3. Opcjonalnie bench: **wyłącznie** `golden/golden-smoke-1pct.yaml` (1 case ≈ 1% setu). Runner wgrywa tylko dokumenty wymagane przez case (nie cały manifest).

## Komendy

```bash
# backend już na :8000 (lokalnie lub compose)
bash scripts/smoke_search.sh

cd bench
uv run ragger-bench run --golden golden/golden-smoke-1pct.yaml --backend http://127.0.0.1:8000
# gdy jest corpus/doc_id_map.yaml po wcześniejszym ingestcie:
uv run ragger-bench run --golden golden/golden-smoke-1pct.yaml --skip-ingest
```

Zakaz: `ragger-bench run` bez `--golden golden/golden-smoke-1pct.yaml` w zadaniach agenta.

## Wynik smoke (2026-11-29T23:20:40Z)

- **Środowisko:** backend `http://127.0.0.1:8000` (poza docker compose w tym worktree).
- **Curl:** JSON + SSE — OK (`scripts/smoke_search.sh`).
- **Bench:** run `20261129T232040Z`, golden `golden-smoke-1pct`, 1 case oceniony, ingest jednego PDF (~6 min).
- **Metryki (1 case, orientacyjnie):** RRF hit@1 0%, hit@5/hit@10 100%; BM25 hit@5/10 100%; kNN hit@10 100%.
- **Raporty:** `bench/reports/20261129T232040Z.{md,json}` (lokalne; nie są miernikiem jakości na 100 case'ach).

## Następny krok jakości

Pełny `ragger-bench run` na `golden-v1` + hit@k/recall — **ręcznie**, właściciel (QA-22).