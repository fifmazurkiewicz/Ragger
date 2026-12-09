# Decisions — search-pipeline-settings

## D-local-1: Default Gemini model
Use `google/gemini-decision-1` via Decisions API (not chat). Thinking unsupported → satisfies „bez rozumowania”. Catalog date 2026-12-09.

## D-local-2: Allowlist
`google/gemini-decision-1` (default), `liquid/d1.2`, `cloudflare/clef-flash`. All Decisions-only; no chat/reasoning path.

## D-local-3: Pipeline shape
Optional `pipeline: { stages: {bm25,knn,drex,rerank}, decider, gemini_model }`. Missing pipeline = today’s defaults. `stages.drex` = decision-filter toggle; `decider` chooses drex_max | gemini_decisions | none.

## D-local-4: Validation status
Forbidden/invalid pipeline → HTTP **422** (owner 2026-12-09); SearchRoute previously mapped all validation to 400.
