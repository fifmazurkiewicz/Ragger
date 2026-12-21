# Langfuse live smoke — RG-qa10-langfuse-live

Jeden przypadek: sync datasetu `golden-v1`, eksperyment Langfuse, porównanie z
baseline QA-08. Nie uruchamia `/answer` ani pełnego benchmarku (D-125).

## Warunki

- W `.env` (ustawia właściciel): `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`,
  `LANGFUSE_BASE_URL` (region projektu), `OPENROUTER_API_KEY`,
  `RAGGER_API_KEY`, `RAGGER_API_KEY_PEPPER`. Nie wklejaj wartości nigdzie indziej.
- `RAGGER_API_KEY_GROUPS` musi zawierać `banki-toip` (grupa przypadku golden),
  jeśli klucz jeszcze jej nie ma.
- Uruchamiaj po merge z głównego checkoutu (`git switch main && git pull`): tam są
  `.env` i PDF-y korpusu w `dane/` (gitignored, D-108).
- Limit kosztu po stronie OpenRouter ≤ 0,20 USD.

## Wykonanie

Własny Qdrant i backend (nie ruszaj `ragger-local` na 8000/5175/6333).
Terminal 1, z katalogu repozytorium:

```bash
docker run -d --rm --name rg-smoke-qdrant -p 127.0.0.1:26346:6333 qdrant/qdrant:v1.16.3
cd backend
QDRANT_URL=http://127.0.0.1:26346 RAGGER_DATA_DIR=.data/smoke \
  RAGGER_API_KEY_GROUPS=banki-toip \
  uv run --group ingest --env-file ../.env uvicorn ragger.main:app --host 127.0.0.1 --port 8010
```

Terminal 2, z katalogu repozytorium:

```bash
./scripts/run-langfuse-smoke.sh
```

Zmienne podane w poleceniu mają pierwszeństwo przed `.env`. Po zakończeniu:
Ctrl+C w terminalu 1, `docker stop rg-smoke-qdrant`.

Skrypt kończy się `PASS` albo `REGRESSION` (kod niezerowy). Baseline pochodzi z
2026-11-29 (inny decyder i starszy indeks), więc `REGRESSION` przy udanej
publikacji oznacza różnicę jakości do obejrzenia, a nie błąd telemetrii.

## Co zobaczyć w Langfuse

1. **Tracing** — trace `v1/search` o `trace_id` z odpowiedzi backendu, pod nim
   spany `bm25`, `knn`, `rrf`, `gemini_decisions`, `rerank`, `search_outcome`
   oraz generacje `gemini_decisions_batch` i `cohere_rerank` (model, tokeny,
   koszt, jeśli dostawca je zwraca).
2. **Treść (D-138)** — Input/Output trace'u to zapytanie i wynik; spany pokazują
   fragmenty z tekstem, a `gemini_decisions` score i `kept` dla każdego. Kluczy
   nigdzie nie ma.
3. **Datasets → `golden-v1`** — przypadki golden (pytania i oczekiwane
   odpowiedzi to publiczny zestaw testowy, nie dane użytkowników).
4. **Eksperymenty** — nazwa to konfiguracja lejka (`"decider":"gemini_decisions"`)
   i znacznik przebiegu; output zawiera ID, strony, ranki i score'y (pełna treść jest w trace), a
   `backend_trace_id` wskazuje trace z punktu 1.
5. Uruchom skrypt dwa razy: ten sam element datasetu, dwa eksperymenty.

W logu backendu **nie** powinno być `langfuse_unavailable`. Skrypt tego nie
sprawdza. `status=401` oznacza złe klucze lub region.

## Dashboard

Widgety (latencja i koszt per etap, fallbacki, P(tak), „nie wiem”) opisuje
[`../ops/langfuse-dashboard-qa15.md`](../ops/langfuse-dashboard-qa15.md). Trzeba
je wyklikać raz w Langfuse Cloud.
