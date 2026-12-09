# Evidence — search-pipeline-settings

## OpenRouter (2026-12-09)
- Chat `GET /api/v1/models`: no `google/gemini-decision-1`.
- Decisions `GET /api/v1/models?output_modalities=decisions`: model present; Thinking N/A.
- Default + allowlist: `google/gemini-decision-1`, `liquid/d1.2`, `cloudflare/clef-flash`.

## Verification
- `uv run pytest tests/test_pipeline_settings.py … -m 'not integration'` — unit pass (allowlist, combos, 422).
- Vitest: `queryPipelineSettings` + panel + App — pass.
- Integration gemini/fallback tests require Qdrant (`server_url`); not run in this session if fixture absent.
- Smoke script: `backend/scripts/smoke_pipeline_drex_vs_gemini.py` (no stack restart); run with `RAGGER_API_KEY` when ready. Budget ≤ $0.10.

## Docs
- D-123 in `docs/vision.md`; IDX-09 In progress in `docs/roadmap.md`; kanban regenerated.
