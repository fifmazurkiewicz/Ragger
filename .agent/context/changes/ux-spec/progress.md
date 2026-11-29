# Progress — ux-spec

Zmiana tylko dokumentacyjna: `docs/ux/frontend-spec.md` (specyfikacja UX frontendu). Bez kodu UI.

| Krok | Status | Notatka |
|---|---|---|
| Plan | Done | 4 role (Sonnet): frontend lead, UX researcher, UI designer, security/identity; synteza do jednego dokumentu |
| Graft | Blocked | `npx @nanonets/graft check` → Permission denied; użyto `rg`/`git show` |
| Wkłady ról | Done | 4/4, tylko odczyt kodu i docs |
| Synteza `docs/ux/frontend-spec.md` | Done | 8 rozdziałów wg szablonu 1:1 |
| Roadmap | Done | UI-14…UI-24 jako Planned (R0, R1, R2, R4, R5), istniejące priorytety bez zmian; wiersz w „Czeka na właściciela” |
| Q-51…Q-57 | Done | `docs/open-questions.md`, status Otwarte |
| Tablica | Done | `scripts/render_roadmap_kanban.py` |
| Testy / lint | Done | brak kodu; skrypt sprawdził, że każde UI-xx i Q-xx ze specyfikacji istnieje w roadmapie/pytaniach; odwołania do OpenAPI i D-xx zweryfikowane `rg` |
| implementation-review | Done (niezależność: brak) | drugie przejście w tej sesji, nie niezależne |
| Diagramy Archify | N/A | brak nowej architektury, tylko opis UX; wireframe’y ASCII w specyfikacji |

## Ograniczenia
- Propozycje (zdarzenia SSE ingestu, pola `cost`/`p_yes`, ścieżki, budżety) oznaczone jako „propozycja”; nie ma ich w kontrakcie.
- Oceny ryzyka w §5 to propozycje do Q-50, właściciel jeszcze ich nie potwierdził.
- Wkłady podagentów nie były niezależnie weryfikowane poza sprawdzeniem odwołań do docs.
