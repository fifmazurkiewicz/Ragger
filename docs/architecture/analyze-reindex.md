# Analizuj i reindeksuj — architektura

[← Strona główna](../index.md)

Stan zgodny z `main` po PR #325. Decyzje: D-148 (tryb), D-152 (modele), D-153 (odporność na błędy LLM),
D-154 (publikacja) w [vision.md](../vision.md). Kontrakt HTTP: [analyze-reindex.openapi.yaml](../api/analyze-reindex.openapi.yaml).
Kod: `backend/src/ragger/analyze_reindex/` (`service.py` sesje i zadania, `store.py` SQLite, `llm.py` klient OpenRouter,
`verify.py` weryfikacja, `estimate.py` koszt).

Diagram stanów: [analyze-reindex.html](analyze-reindex.html) (źródło: `analyze-reindex.lifecycle.json`).

## Przepływ

Sesja dotyczy całej grupy (albo jednego dokumentu) i przechodzi przez stany:
`analyzing → awaiting_answers → planning → awaiting_plan_approval → running → review → published`
oraz `rolled_back`, `failed`, `cancelled`. Na grupę przypada jedna aktywna sesja. Tryb jest zawsze włączony
(D-148, bez flagi środowiskowej); dostęp daje scope `analyze_reindex` albo sesja użytkownika z rolą właściciela/administratora grupy.

1. **Analiza i dialog** — generator czyta dokumenty grupy, zadaje pytania; człowiek odpowiada.
2. **Plan** — operacje i szacunek kosztu; akceptacja planu (`confirm_cost_usd` ≥ górna granica szacunku) jest jawną zgodą na reindeksację.
3. **Zadanie** — pozycje (notatki/fragmenty) powstają w osobnej warstwie analizy w Qdrant, ukrytej przed search/answer do publikacji.
4. **Przegląd** — akceptacja, odrzucenie, regeneracja, decyzja zbiorcza (`items/bulk`).
5. **Publikacja** (`publish`) przełącza widoczność; `rollback` przywraca wersję domyślną.

## Modele (D-152)

| Rola | Zmienna | Domyślnie |
|---|---|---|
| Generator | `ANALYZE_REINDEX_MODEL` | `google/gemini-3.8-flash` |
| Weryfikator | `ANALYZE_REINDEX_VERIFIER_MODEL` | `anthropic/claude-haiku-5-5` |

Weryfikator musi pochodzić z innej rodziny niż generator (ten sam model w obu rolach → 422). Twardy limit kosztu sesji to `max_cost_usd`.

## Odporność na błędy LLM (D-153)

- Klient (`llm.py`) ponawia do 3 prób z odstępami 2 s i 6 s błędy przejściowe; ucięty JSON powtarza z podwojonym `max_tokens` (sufit 16000);
  statusy 401/402/403/404 nie są ponawiane.
- Błąd jednej partii generatora nie kończy sesji: ostrzeżenie trafia do `progress.warnings`, fragmenty do `uncovered_chunk_ids`.
  Sesja kończy się `failed/llm_unavailable` dopiero przy błędzie trwałym, trzech nieudanych partiach z rzędu albo braku jakiejkolwiek pozycji.
- Błąd weryfikatora oznacza brak werdyktu (`partial`); praca generatora zostaje.
- Restart serwera w stanie `running`: jeśli są już pozycje, sesja przechodzi do `review` z ostrzeżeniem; w pozostałych stanach przejściowych
  (`analyzing`, `planning`, albo `running` bez pozycji) kończy się `failed` z kodem `interrupted`.

## Publikacja (D-154)

Publikacja ukrywa tylko fragmenty domyślne będące źródłem publikowanej pozycji (oraz ich dokładne duplikaty w dokumencie); dokument wykluczony
w planie jest ukrywany w całości. Fragmenty bez pozycji i źródła pozycji odrzuconych zostają widoczne. Nowa publikacja najpierw cofa poprzednią
dla tego samego zakresu. Błąd indeksu w trakcie cofa zmianę widoczności i zwraca 503 `index_unavailable`.

## Widoczność w wyszukiwaniu

Niepublikowane warstwy analizy i kosz nie wracają w `/v1/search` ani `/v1/answer` dla nikogo, także admina (`docs/acl.md`).
