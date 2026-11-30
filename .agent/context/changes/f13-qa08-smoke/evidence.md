# QA-08 evidence / regression table

Sources: accepted owner scope, docs/testing-strategy.md, quality-vision D-38.

| Test | Observable behavior | Regression caught |
|---|---|---|
| equal/regressed smoke | PASS then exit1 with delta/case/stage | false green |
| tolerance boundary/improvement | equal threshold passes, greater drop fails | incorrect tolerance direction/boundary |
| missing stage/metric | exit1 even without numeric comparison | lost coverage hidden |
| mismatched/invalid report | exit2, generic safe error | incompatible golden/case/config accepted |
| invalid tolerance | exit2 for NaN/Inf/out-of-range | disabled regression gate |
| malformed/missing file | safe exit2 | traceback or raw secret body printed |

Initial red: compare command absent. Green: first full bench pytest 199 passed,
1 skipped; 15 focused tests after extra validation. Strict mypy, ruff lint/format
pass. Offline self-compare on existing reports/20261129T232040Z.json: PASS.
Deliberate break: hardcoded regression flag false; focused regression test failed;
source immediately restored. No benchmark (full or paid) run.
Independent review approved, no blocking findings. Canonical delivery on GitHub PR.
