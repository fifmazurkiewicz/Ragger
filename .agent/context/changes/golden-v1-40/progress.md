# Progress — golden-v1-40

Decyzja właściciela 2026-11-29 (QA-04): roboczy golden-v1 = pierwsze 40 kandydatów (zamiast 100). Zakres: dane + dokumenty, bez kodu i bez płatnych wywołań.

| Krok | Status | Notatka |
|---|---|---|
| Plan | Done | `promote --draft 40` (istniejące narzędzie) → `validate`; D-119 w `docs/vision.md`; QA-04/QA-22/„Czeka na właściciela” w roadmapie; tablica |
| `bench/golden/golden-v1.yaml` | Done | 40 case'ów, `status: draft`, `review_status: pending`; `validate`: OK |
| Dokumenty | Done | D-119, roadmap, `bench/README.md`, progress `golden-set-v1` |
| Testy | Done | bench: 108 passed, ruff check/format OK |
| Implementation review | Done (drugie przejście, nie niezależne) | patrz niżej |

## Przegląd (drugie przejście, nie niezależne)
- Plik golden to podzbiór wcześniejszych 100 — te same pierwsze case'y (potwierdzone przez `promote`, brak nowych wywołań API; `spend.yaml` bez zmian).
- Rozkład `kind` w 40 odbiega od planu (pierwsze w kolejności generowania); do poprawki po przeglądzie 150 przez właściciela.
- Ryzyko: wyniki QA-22 na 40 przypadkach są mało stabilne statystycznie — traktować jako wstępne.
- Testy nowe: nie dotyczy (brak zmian w kodzie; dane walidowane istniejącym `validate`).
