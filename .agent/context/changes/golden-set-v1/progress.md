# Progress — golden-set-v1

Kanoniczny zapis wykonania. Stan na 2026-11-29: **bezpieczny punkt zatrzymania** —
handoff decyzji właściciela i diagramu R0 zastosowany przez ragger-codex na
`feat/r0-search`; bez implementacji IDX/API/compose. SH-13 (kontrakty, Claude) nadal
blokuje pełne R0 search.

| Krok | Status | Notatka |
|---|---|---|
| Frame / research / decisions / plan | Done | 2026-11-29 |
| Przegląd planu | Done | drugie przejście, nie niezależne |
| Korpus (pobranie) | Done (PKO) | 119 PDF w `dane/PKOBP/`; import → `bench/corpus/manifest.yaml`, sha256 OK; golden v1 = tylko PKO (D-98) |
| Pakiet `bench/` (validate, import, extract, generate, review, promote) | Done | 108 testów, mypy strict, ruff |
| Ekstrakcja Docling (QA-23) | Done | 119/119 dokumentów, 660 stron (241 z tabelami, 11 prawie pustych) |
| Generowanie kandydatów | Done | zgoda < 1 USD (Q-48); 150 kandydatów w 48 wywołaniach, **$0.3727** (wszystkie koszty z `usage.cost` OpenRoutera); księga `bench/golden/spend.yaml`, budżet łączny 0,99 USD, zostaje ~$0.62 |
| Roboczy golden-v1 | Done | D-118: pierwszych 100 poprawnych, `status: draft`, `review_status: pending` |
| Implementation review | Done | runda 1: 10 ustaleń (`reviews/`); runda 2 (limit kosztu, draft): niezależny agent, 7 ustaleń naprawionych — niżej |
| Dokumenty + tablica | Done | Q-48 → D-118, QA-04, README, `bench/README.md`, `docs/development.md` (port 8767, `--env-file`) |
| PR #1 → `main` / SH-06 | Done | CI zielone (gitleaks, backend, frontend, bench); PR #1 scalony według potwierdzenia właściciela |
| Handoff decyzji i diagramu R0 | Done | Zastosowano brakujące zmiany patcha z zachowaniem aktualizacji PR #1; D-112…D-117, ADR/OpenAPI/ryzyka/roadmapa; diagram w `docs/architecture/r0-target.*` |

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
- Wpisy w rejestrze decyzji wymagają aktualizacji po przeglądzie: rozkład `kind` w roboczym secie (32/26/20/12/10) odbiega od planu, bo to pierwsze 100 w kolejności generowania.
- Archiwizacja zmiany i lekcje do Grafta — po zweryfikowanym golden-v1.
- Uwaga dla przeglądu: część pytań `abstain` może mieć jednak odpowiedź w korpusie (np. ubezpieczenia podróżne PKO) — sprawdzić w review.

## Weryfikacja handoff R0 — 2026-11-29

- Archify: validate, deliver, check i browser-check PASS (ponowienie poza sandboxem); bez ręcznej oceny wizualnej. Źródło identyczne z handoff.
- Roadmapa i tablica odświeżone; `git diff --check` PASS. Dedykowany formatter docs nie jest skonfigurowany.
- Niezależny implementation-review: approve po poprawce tabeli QA-24 (REV-011).
- Graft `check`: niedostępny, Permission denied również poza sandboxem; użyto skupionych odczytów.
- IDX-01, API-11 i SH-12 nierozpoczęte; pełne R0 search nadal czeka na SH-13 (Claude).
