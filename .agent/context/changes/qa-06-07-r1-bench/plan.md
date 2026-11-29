# Plan — QA-06 + QA-07 (R1 bench: ślad dowodu, lejek, metryki)

**Zaakceptowane przez koordynatora** (2026-11-29).

## Cel

Rozszerzyć `ragger-bench run` o ślad dowodu per etap (R0 + opcjonalne R1: Drex, Cohere/rerank, kontekst, cited),
lejek utraty dowodu oraz metryki: MRR, nDCG@10, precyzja filtra Drex (gdy dostępna pula RRF),
latencja i koszt z `timings_ms` / opcjonalnych `costs_usd`.

Bez zmian kontraktu backendu — pola R1 opcjonalne w Pydantic (`FragmentStages`, opcjonalna `rrf_pool` w odpowiedzi).

## Zakres

- `search.py`: etapy `drex`, `rerank`, `context`; `DrexStage.p_yes`; `SearchResponse.rrf_pool`, `costs_usd`
- `trail.py`: ślad per dowód, lejek zagregowany
- `metrics.py`: MRR, nDCG@10, drex precision, rozszerzone etapy
- `runner.py` + `report.py`: zapis śladu i lejka w json/md
- `fake_api.py` + testy jednostkowe (sieć zablokowana)

## Poza zakresem

- Prawdziwe API R1, `cited` z LLM (pole null gdy brak danych)