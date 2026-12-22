# RG-remove-drex — progress

Decision: D-140 (`docs/vision.md`). Contract 3.0.0 (`docs/api/CHANGELOG.md`).

## Risk scenarios (impact / likelihood; proposed, owner to confirm)

| Scenario | Rating | Cover |
|---|---|---|
| A client still sending `drex_max` / `stages.drex` gets 422 and loses search (SimplyBot sends no `pipeline`, checked on its `origin/main`) | high / low | `test_removed_drex_settings_are_rejected`, contract governance |
| Saved browser or bench configuration with `drex_max` breaks search after the upgrade | medium / medium | `queryPipelineSettings.test.ts`, `test_saved_drex_max_pipeline_moves_to_gemini_decisions` |
| Upgrade loses the operator's other prompt overrides | high / low | `test_migration_drops_only_the_removed_drex_override` |
| AG-02/AG-03 judge behaves differently on Gemini at threshold 0.75 (calibrated on Drex, D-77) | medium / medium | stubbed tests only; no paid calibration run |

## Verification (local)

Backend 1066 passed, 5 skipped (Qdrant 127.0.0.1:26346); bench 302 passed, 1 skipped, quality gate recall@5 0.950;
frontend 307 passed, lint, typecheck, build. No paid provider calls.
