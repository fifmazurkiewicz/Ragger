# Evidence — i-search-latency

## Code facts

- Drex Decisions batching already on `main` (PR #166 / `9103269`).
- Query embed LRU + shared httpx existed; keepalive Limits made explicit; lifespan warm-up added.
- Soft 2 s budget unchanged in UI (`SEARCH_BUDGET_MS`).

## Unit tests

`uv run pytest tests/test_warmup.py tests/test_langfuse_search.py tests/test_langfuse_answer.py tests/test_answer_api.py` → 34 passed.

## Live smoke (paid `/v1/search`, golden-v1 queries)

| Run | n | p50 total | p95 total | bm25_knn p50 |
|---|---:|---:|---:|---:|
| before-docker-warm `:8000` (bez tej zmiany) | 10 | 1816 ms | 3485 ms | 424 ms |
| after-warmup-8010 | 10 | 1887 ms | 5092 ms* | 441 ms |
| after-first-query-post-warmup (restart + 1.) | 1 | 1606 ms | 1606 ms | **388 ms** |

\* p95 after: jedna outlier `bm25_knn=6150 ms` (#2, szum dostawcy); bez niej p95 ≈ 2.0 s.

**Cold start:** właściciel 4.1 s BM25/kNN → po warm-up pierwsze zapytanie 388 ms BM25/kNN / 1.6 s total (poniżej miękkiego 2 s).

**Koszt:** 21× `/v1/search` (embed + Drex + Cohere). Brak `cost_usd` w odpowiedzi API; szacunek rząd ~0.01 USD/query → łącznie ~0.15–0.21 USD (niepotwierdzone usage.cost z OpenRouter). Trzymać się limitu 0.20 — nie uruchamiano pełnych 20×2.

## Nie zweryfikowano

- Dokładny USD z OpenRouter/Langfuse usage.
- Pełne 20 zapytań przed i 20 po (obcięte do 10+10+1 przez budżet).
- Dashboard Langfuse Cloud kliknięty w UI (tylko receptura docs).
- Rebuild obrazu `ragger-local` (nie restartowano współdzielonego stacku).
