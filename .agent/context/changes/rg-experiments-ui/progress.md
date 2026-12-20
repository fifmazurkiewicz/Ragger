# progress — rg-experiments-ui

- 2026-12-20: worktree `/Users/Filip/dev/Ragger/.worktrees/cursor-experiments`, gałąź `feat/rg-experiments-ui` od `b6ae8d5`.
- Graft MCP niedostępny; lokalny `graft build` OK.
- Ekran Laboratorium zaimplementowany; poprawki po niezależnym review.
- Lokalne bramki frontendu: format, lint, typecheck, test, build.
- PR `--base main` po commicie; bez merge.
- 2026-12-20: CI PR 268 `bench` czerwony — `uv run mypy` w `bench/tests/test_lab.py` (odziedziczone z runnera, PR 262 ten sam fail). Dodane adnotacje typów; lokalnie mypy, ruff i pytest bench zielone. Review niezależny: approve.
