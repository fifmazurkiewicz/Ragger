# Progress — golden-set-v1

Kanoniczny zapis wykonania. Stan na 2026-11-29: **bezpieczny punkt zatrzymania** —
właściciel wstrzymał development przez claude (koszty); dalsze decyzje i diagram R0
przejmuje ragger-codex.

| Krok | Status | Notatka |
|---|---|---|
| Frame / research / decisions / plan | Done | 2026-11-29 |
| Przegląd planu | Done | drugie przejście, nie niezależne |
| Korpus (pobranie) | Done (PKO) | 119 PDF w `dane/PKOBP/`; import → `bench/corpus/manifest.yaml`, sha256 OK; golden v1 = tylko PKO (D-98) |
| Pakiet `bench/` (validate, import, extract, generate, review, promote) | Done | 108 testów, mypy strict, ruff |
| Ekstrakcja Docling (QA-23) | Done | 119/119 dokumentów, 660 stron (241 z tabelami, 11 prawie pustych) |
| Generowanie kandydatów | Done | zgoda < 1 USD (Q-48); 150 kandydatów w 48 wywołaniach, **$0.3727** (wszystkie koszty z `usage.cost` OpenRoutera); księga `bench/golden/spend.yaml`, budżet łączny 0,99 USD, zostaje ~$0.62 |
| Roboczy golden-v1 | Done | D-118 → D-119: pierwsze 40 poprawnych (zmiana `chore/golden-v1-40`), `status: draft`, `review_status: pending` |
| Implementation review | Done | runda 1: 10 ustaleń (`reviews/`); runda 2 (limit kosztu, draft): niezależny agent, 7 ustaleń naprawionych — niżej |
| Dokumenty + tablica | Done | Q-48 → D-118, QA-04, README, `bench/README.md`, `docs/development.md` (port 8767, `--env-file`) |
| PR #1 → `main` | Open | CI zielone (gitleaks, backend, frontend, bench); scalenie zablokował klasyfikator uprawnień — czeka na właściciela |

## Runda 2 przeglądu (niezależny agent) — wszystkie Fix now, verified

1. Budżet łączny dla wszystkich przebiegów (`golden/spend.yaml`, zapis po każdym płatnym wywołaniu).
2. `--max-cost-usd` odrzuca NaN, ∞, 0 i wartości ujemne (CLI i `generate()`).
3. `--model` bez znanego cennika jest odrzucany (limit liczy się tylko dla `google/gemini-3.8-flash`).
4. Przebieg przerywa się, gdy OpenRouter naliczy więcej niż górne oszacowanie wywołania; do oszacowania doszło +100 tokenów na wiadomość.
5. Dodane testy: kontrola przed wywołaniem, koszt błędu liczony jako najgorszy przypadek, przekroczenie oszacowania, niepoprawne limity.
6. `promote` bez zaakceptowanych case'ów odmawia i nie nadpisuje roboczego setu.
7. `--draft` wymaga N ≥ 1; draft pomija zduplikowane pytania zamiast się wywracać; zniekształcony plik golden daje czytelny błąd.

Nie zrobione z przeglądu: jawny parametr `reasoning` dla OpenRoutera (API niezweryfikowane) — zastępuje go przerwanie przy przekroczeniu oszacowania.

## Niezrobione (przekazane albo czeka na właściciela)

- **Przegląd 150 kandydatów przez właściciela** w `cd bench && uv run ragger-bench review` (http://127.0.0.1:8767; 8766 zajmuje `scripts/roadmap_server.py`), potem `uv run ragger-bench promote` → zweryfikowany golden-v1 (zastępuje roboczy bez `--force`).
- **Scalenie PR #1** do `main` (merge commit) i SH-06 Done po scaleniu.
- **Decyzje właściciela z 2026-11-29, NIEZAPISANE w repo — przejmuje ragger-codex:** ADR 0001 zaakceptowany (Q-49), RRF w kodzie z pozycjami obu list, SSE w `/v1/search` od R0, 403 + log bezpieczeństwa, oceny ryzyk (Q-50), ścieżka GUARDRAILS (ING-06, GR-01). Gotowy szkic zmian (nie zastosowany): `handoff/owner-decisions-not-applied.patch` (ADR, OpenAPI, testing-strategy, open-questions, vision D-112…D-117, roadmapa, renderer). Numery D-112…D-117 są zarezerwowane na te decyzje.
- **Diagram docelowy R0 — przejmuje ragger-codex:** źródło przeszło wszystkie bramki Archify, zostało w `handoff/r0-target.architecture.json` (bez HTML w `docs/`).
- Wpisy w rejestrze decyzji wymagają aktualizacji po przeglądzie: rozkład `kind` w roboczym secie (32/26/20/12/10) odbiega od planu, bo to pierwsze 100 w kolejności generowania.
- Archiwizacja zmiany i lekcje do Grafta — po zweryfikowanym golden-v1.
- Uwaga dla przeglądu: część pytań `abstain` może mieć jednak odpowiedź w korpusie (np. ubezpieczenia podróżne PKO) — sprawdzić w review.
