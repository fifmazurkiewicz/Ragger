# H3 + AG-01 — progress

## Diagnoza H3 (2026-12-07, Debug Search na żywym :8000, tylko odczyt)
- Pytanie id 3: BM25 50 / kNN 50 / RRF 30 kandydatów — **Drex odrzucił 30/30** (P(yes) ≤ 0,52 < 0,75) → `abstain`, 0 fragmentów.
- Wiersz z odpowiedzią („3% od wartości transakcji min. 10 zł", wypłata za granicą poza EOG) jest w chunkach (`05-dzial-i…` s.2, RRF poz. 19–27). Przyczyna: słownictwo („poza EOG" vs „na terytorium innego niż Polska kraju EOG"), nie brak w indeksie.
- Decyzja D-123: bez reindeksu PKOBP; brak wpisu w open-questions (reindeks niepotrzebny).

## AG-01 — zrobione
- `query_rewrite.py`: `normalize()` + prompt `prompts/query_normalize.md` (edytowalny w Admin → Prompty).
- `search_api.py`: normalize przed BM25/kNN/Drex gdy brak historii; `trace.query_rewrite`, `timings_ms.rewrite`; miękki budżet (log + `over_budget`).
- `answer_api.py`: flaga `query_prerewritten` (bez podwójnego rewrite); naprawa `NameError: debug` w `_answer` (błąd na `main`: każdy nie-bramkowany `/v1/answer` padał).
- Config: `QUERY_NORMALIZE_ENABLED`, `QUERY_REWRITE_SOFT_BUDGET_S` (.env.example, OpenAPI).

## Weryfikacja
- `pytest` 699 pass / 33 skip; ruff, mypy czyste. Nowe: `tests/test_ag01_query_normalize.py` (7).
- Smoke płatny (~<0,01 USD, 4 rewrite + 7 search): id 3 0 → 2 trafienia; „liczby słownie" → „125 zł"; rewrite ≈3,2–3,7 s (stąd budżet 4 s). Case golden `colloquial` w grupie `banki-toip`: 403 dla klucza simplybot — niezweryfikowane retrieval, tylko jakość przepisania.
- Nie zweryfikowano: pełny stos z moim kodem (kopia danych z kontenera odmówiona; wiring tylko testami), wpływ na golden/bench (właściciel).
