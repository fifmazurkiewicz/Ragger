# Research — search-pipeline-settings

**Date checked:** 2026-12-09

## OpenRouter catalog

### Chat models (`GET /api/v1/models`, no key)
`google/gemini-decision-1` **absent** (also `GET .../models/google/gemini-decision-1` → 404).

### Decisions models (`GET /api/v1/models?output_modalities=decisions`)
`google/gemini-decision-1` **present**. Endpoint: `POST /api/alpha/decisions` (same as Drex Max).

| Model | Input $/M tokens | Output | Notes |
|---|---|---|---|
| `google/gemini-decision-1` | 0.10 | 0 | Default; Thinking **Not supported** (Google AI Studio / product page) |
| `liquid/d1.2` | 0.02 | 0 | Cheap high-throughput alternative |
| `cloudflare/clef-flash` | 0.038 | 0 | Fast Decisions alternative |

No chat `reasoning` / `effort` parameters apply — Decisions models return typed `noul` probabilities, not completion/reasoning tokens. Response usage has no reasoning token field for these models.

## Existing code
- `OpenRouterDrexNoul` hardcodes `nace-ai/drex-max` + Decisions API batching (≤16 questions).
- `search_events` always runs BM25‖kNN → RRF → Drex → Cohere.
- UI Search/Answer have no per-query pipeline panel; `PersistentDetails` + localStorage pattern exists.
