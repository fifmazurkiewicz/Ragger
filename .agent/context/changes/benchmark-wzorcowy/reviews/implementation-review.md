# Implementation review — benchmark-wzorcowy

Zakres: diff względem `origin/main` (1d22b75) i nowe pliki. Drugi przebieg autora —
**nie jest niezależny** (nie uruchomiono osobnego agenta).

## Znaleziska

- Średnie (F1): pytania `must_abstain` o soboty i konto w euro dało się częściowo wywnioskować
  z dokumentu („w dni robocze”, „rachunki w złotych”). Zastąpione pytaniami o tematy
  nieobecne w tekście.
- Informacyjne: 3/17 fałszywych abstain w domyślnym lejku (zachowanie produktu, nie tej zmiany).
- Informacyjne: runner nie przekazuje `groups` do `/v1/search` (tak było wcześniej) —
  ewaluację trzeba puszczać na backendzie z samym dokumentem (opisane w README).

## Pokrycie, testy, bezpieczeństwo

- `bench`: pytest 305 passed / 1 skipped, ruff, format, mypy — OK; `mkdocs build --strict` — OK.
- `ragger-bench validate`: 20/20; ewaluacja wykonana (README benchmarku).
- Treść w pełni fikcyjna, kontakty maskowane; klucze backendu tylko w git-ignored `.local/`.
- Gitleaks: brak lokalnie — sprawdza CI.

Wynik: approve.
