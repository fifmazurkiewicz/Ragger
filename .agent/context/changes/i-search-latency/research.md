# Research — i-search-latency

## Verified repo facts

| Fact | Source |
|---|---|
| Soft 2 s search budget + „przekroczono budżet” in UI | `frontend/.../funnelUtils.ts` `SEARCH_BUDGET_MS = 2000`; `SearchFunnel.tsx` |
| Shared `httpx.AsyncClient()` for embeddings/Drex/rerank/answer/Langfuse | `backend/src/ragger/main.py` lifespan |
| Query embedding LRU cache (`cache_size=256`) | `OpenRouterEmbeddings.embed_query` |
| Drex Decisions batched (max 16 Q / request, parallel `gather`) | `drex.py`; tip `9103269` **is ancestor of** `origin/main` (PR #166) |
| Drex soft timeout 5 s (skip filter, do not abort search) | `DREX_BUDGET_MS = 5000` |
| spaCy model loaded lazily on first `lemmas()` | `PolishBM25.lemmas` → `load_polish_model()` |
| No startup warm-up today | `graft_find_all` warmup/preload → only lifespan |
| Langfuse spans: bm25, knn, rrf, drex, drex_batch, rerank/cohere, llm + usage/cost when provider sends them | `langfuse_trace.py`, search/answer paths |
| QA-15 Planned | `docs/roadmap.md` |
| QA-01 tracing Done on main | PR #228 etc. |

## External

- OpenRouter Decisions API caps 16 questions/request (already encoded as `DECISIONS_MAX_QUESTIONS`).

## Unknowns

- Exact USD for ~20 live searches on this corpus (measure and stop at $0.20).
- How much of cold 4.1 s is spaCy vs first embedding vs Qdrant (warmup should clarify).

## Alternatives considered

1. Hard-cancel search at 2 s — **rejected** (owner: soft only).
2. Re-implement Drex batching — **noop** (already on main).
3. New embedding cache layer — **noop** (exists).
4. Eager spaCy + connection/embedding warm-up — **preferred**.
5. QA-15 as new secrets/SDK — **rejected** (config/docs only).
