# J / AG-02 + AG-03 — progress

## Decyzje (D-125)
- Flagi: `agent: {search_loop, verify_grounding}` w `SearchRequest` (dziedziczy `AnswerRequest`); domyślnie `null` = bez zmian dla SimplyBota. `feat/search-pipeline-settings` nie jest na main → osobne pole `agent` zamiast `pipeline.agent` (po jej merge: przenieść pod `pipeline`, panel UI dołożyć wtedy).
- Sędzia wystarczalności i weryfikator zdań: Drex Max `noul` (`OpenRouterDrexNoul.judge`, partie ≤16). Decider z lejka (Gemini decisions) — po merge panelu.
- Doprecyzowanie: `OpenRouterQueryRewriter.refine` + `prompts/query_refine.md`, Haiku 5.5 bez rozumowania (D-124).

## Zrobione
- `agent.py` (`judge_sufficiency`, `verify_grounding`), pętla w `search_events` (maks. 3 kroki, wybór najlepszego kroku), `answer_api` (AG-03 po generacji), kontrakty + `docs/api/search.openapi.yaml`.
- Testy: `tests/test_ag02_ag03_agent.py` (14), całość 727 pass / 33 skip; ruff, mypy czyste.

## Ryzyka / scenariusze (do potwierdzenia przez właściciela)
| Scenariusz | Wpływ | Prawdop. | Pokrycie |
|---|---|---|---|
| Pętla bez końca / koszt (abuse: flaga w żądaniu) | wysoki (koszt) | niskie | test: maks. 3 wyszukiwania, powtórzenie zapytania kończy |
| Sędzia niedostępny psuje wynik | średni | średnie | test: zostaje krok 1 / odpowiedź bez zmian + `grounding_skipped` |
| Weryfikator usuwa poprawne zdania (fałszywy brak pokrycia) | średni | średnie | tylko pomiar właściciela na golden |
| Domyślne zachowanie zmienione | wysoki | niskie | testy: brak `agent` = 1 przebieg, brak sędziego, `grounding: null` |

## Nie zweryfikowano
- Smoke na żywo (z/bez, trafność i latencja): brak klucza w środowisku, brak działającej instancji z kluczem dla mnie; koszt 0 USD. Skrypt gotowy.
- Wpływ na golden/bench (właściciel). UI przełączników (czeka na merge panelu lejka). Tryb `style=voice` + AG-03 (weryfikacja po deadline głosowym nie ograniczona budżetem).

## Niezależny review (świeży agent, 2026-12-09) — dyspozycje
- Naprawione: (1) `rewritten_query` per krok (snapshot), (2) sędzia/doprecyzowanie dostają pytanie po rozwiązaniu historii/głosu, (3) AG-03 pominięte w `style=voice`, limit 12 zdań (`grounding_skipped`), (4) podział zdań: cytat po kropce i markery list, (5) zachowane zdania bez `[n]` zachowują źródła.
- Zostaje (udokumentowane): tokeny strumienia przed weryfikacją (event `answer` autorytatywny, D-125); powtórzone eventy `stage` przy pętli; pętla AG-02 nie ma twardego budżetu w `style=voice` (miękkie budżety, decyzja właściciela).
- Po poprawkach: 729 pass / 33 skip, ruff, mypy czyste.

## 2026-12-09 — merge origin/main (#234, D-123) + przeniesienie pod `pipeline`
- Flagi są teraz `pipeline.agent.{search_loop, verify_grounding}` (`SearchPipelineSettings.agent`, domyślnie wyłączone); osobne pole `agent` usunięte.
- Konflikty: `search_api.py` (pętla AG-02 przepisana na `decision`/`decision_ms`/`_resolve_decider`; sędzia = zawsze Drex Max z `pipeline.drex`, niezależnie od deciderów lejka), `answer_api.py`, `contracts/search.py`, kanban (przerenderowany).
- UI: dwa checkboxy w `QueryPipelineSettingsPanel` (+ localStorage, `agent` wysyłane tylko gdy włączone — domyślne body bez zmian) i test.
- Testy: backend 742 pass / 35 skip, ruff, mypy; frontend 250 pass, tsc, eslint, prettier.
