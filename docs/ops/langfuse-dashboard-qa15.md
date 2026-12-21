# QA-15 — Dashboard Langfuse (latencja, koszt, fallbacki, P(tak), „nie wiem”)

Konfiguracja w **Langfuse Cloud** na istniejących spanach Raggera. **Bez nowych sekretów** — użyj już ustawionych `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` / `LANGFUSE_BASE_URL` (jak QA-01). Przy braku kluczy tracing jest wyłączony.

## Spany i metadane (źródło w kodzie)

| Nazwa | Typ | Co mierzyć |
|---|---|---|
| `bm25`, `knn` | span | Latencja retrieval; `metadata.candidate_count` |
| `rrf` | span | Fuzja lokalna |
| `drex` | span | Filtr decydera (nazwa `drex` zachowana dla kompatybilności, D-132 — także dla Gemini Decisions); `metadata.skipped`, `metadata.p_yes_values` (pełny rozkład P(tak)), `metadata.candidates` (ocalali) |
| `drex_batch` | generation | Koszt/usage Decisions (gdy OpenRouter zwróci `usage.cost`) |
| `rerank` / `cohere_rerank` | span / generation | Latencja i koszt Cohere; `metadata.skipped` |
| `llm` | generation | Odpowiedź Gemini; usage/cost |
| `router` | span / generation | Klasa zapytania |
| `search_outcome` | span | `budget_exceeded` (miękki próg 2000 ms), `total_ms`, `abstain`, `drex_skipped`, `rerank_skipped` |
| `answer_outcome` | span | `abstain` („nie wiem” / dopytanie po stronie odpowiedzi), `degraded`, `total_ms` |

Trace root: `v1/search` albo `v1/answer` (`input` = pytanie). Soft budżet UI = 2 s — **nie przerywa** odpowiedzi; flaga w UI i `search_outcome.metadata.budget_exceeded`.

## Widgety dashboardu (Cloud UI)

1. **Latencja per etap** — chart: avg/p95 duration of spans `bm25`, `knn`, `drex`, `rerank`/`cohere_rerank`, `llm` (filter `name`).
2. **Koszt per etap** — sum `costDetails.total` na generations `drex_batch`, `cohere_rerank`, `llm`.
3. **Fallbacki** — share of traces where `search_outcome.metadata.drex_skipped` or `rerank_skipped` is true (or parent span `metadata.skipped`).
4. **Rozkład P(tak)** — histogram / distribution over numeric values in `drex.metadata.p_yes_values` (threshold product = 0,75).
5. **Odsetek „nie wiem”** — rate of `answer_outcome.metadata.abstain = true` (or `search_outcome.abstain` for empty retrieval). Optionally split by `router.metadata.query_class`.
6. **Przekroczenie budżetu** — rate of `search_outcome.metadata.budget_exceeded = true`.

## Filtry operacyjne

- Environment / time window jak zwykle w Langfuse.
- Tylko produkcja vs lokal: taguj po `LANGFUSE_BASE_URL` projektu albo osobny projekt Cloud.
- Korelacja z UI: `trace_id` z odpowiedzi API / linku UI-05.

## Czego tu nie ma

- Nowych zmiennych środowiskowych ani kluczy.
- Automatycznego exportu definicji dashboardu (Cloud UI; ten plik = kanoniczna receptura).
- Pełnego bench kosztów — to właściciel (QA-22); agenci tylko smoke ≤ $0.20.
