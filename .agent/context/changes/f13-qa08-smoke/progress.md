# QA-08 smoke comparison

Approved: compare baseline/current golden-smoke-1pct reports offline, per-stage
metric deltas and regressed case IDs; default absolute tolerance 0, exit 1 for
regression, 2 for invalid/incomparable input. Branch feat/f13-qa08-smoke from main.
No full benchmark, paid calls, roadmap edits or latency gates.

Risk map: docs/testing-strategy.md; source quality-vision §4 / D-38 and owner scope.
- False green from missing metrics/stages/cases (medium/high): tests must reject
  incomparable reports or flag removed stages/metrics as regressions.
- Invalid values (NaN, out of range, invalid tolerance) (medium/medium): validation.
- Secrets in malformed report printed (high/low abuse): safe generic CLI errors.
- Tolerance boundary and improvement classification (medium/medium): exact deltas.

Implementation pending. Canonical delivery state follows GitHub PR.

Implementation complete; independent review approved. Focused tests 15 passed;
first full bench pytest199 passed/1 skipped. Lint/format/strict mypy green.
Offline self-compare passed. No full benchmark or roadmap edits.
Delivery state follows the PR for feat/f13-qa08-smoke; next task is F14 trace audit.
