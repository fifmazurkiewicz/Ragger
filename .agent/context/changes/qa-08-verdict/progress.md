# Postęp — QA-08

**Zaakceptowane przez koordynatora** (plan + implementacja).

## Zrobione

- `bench/src/ragger_bench/compare.py`: tolerancje, werdykt per etap/metryka, case'y dobrze→źle, D-38 (≥3).
- CLI `ragger-bench compare` (`--baseline`, `--ci`, `--no-git`).
- `bench/baseline/tolerances.yaml`, dokumentacja w `bench/README.md`.
- Testy `tests/test_compare.py` (syntetyczne raporty).
- `docs/roadmap.md` QA-08 → Done; odświeżony kanban.

## Weryfikacja

- `uv run ruff check .` — OK
- `uv run mypy` — OK
- `uv run pytest -q` — 248 passed, 1 skipped

## Implementation review (bieżąca sesja, nie niezależny reviewer)

- Logika D-38: regresja przy metryce poniżej tolerancji lub ≥3 case'y dobrze→źle — zgodne z `docs/quality-vision.md`.
- Brak `baseline/report.json` w repo (dopóki pierwszy stabilny run); fallback `git:origin/main` gdy plik istnieje na main.
- Latencja w werdykcie tylko gdy oba raporty mają `latency` (opcjonalnie).
- Ryzyko: brak commitowanego baseline na main do czasu QA-22 — użytkownik musi wskazać `--baseline` do pliku lokalnego.

## Otwarte

- QA-17: podpięcie `--ci` w GHA po ustaleniu baseline w CI.