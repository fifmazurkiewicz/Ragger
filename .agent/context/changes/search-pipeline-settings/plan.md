# Plan — search-pipeline-settings

1. Contracts: `SearchPipelineSettings` + allowlist; extend `StageEvent`.
2. Parameterize `OpenRouterDrexNoul(model=...)`; retrieve stage flags.
3. Wire `search_events` (+ answer via shared path) for pipeline, Langfuse metadata, gemini stage timing.
4. UI panel + localStorage + API client wiring (Search + Chat Answer).
5. pytest + Vitest + smoke script; D-123; roadmap IDX-09; PR.
