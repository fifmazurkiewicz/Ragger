# H3 + AG-01 — progress

## Diagnoza H3 (2026-12-07, Debug Search na żywym :8000, tylko odczyt)
- Pytanie id 3: BM25 50 / kNN 50 / RRF 30 kandydatów — **Drex odrzucił 30/30** (P(yes) ≤ 0,52 < 0,75) → `abstain`, 0 fragmentów.
- Wiersz z odpowiedzią („3% od wartości transakcji min. 10 zł", wypłata za granicą poza EOG) jest w chunkach (`05-dzial-i…` s.2, RRF poz. 19–27). Przyczyna: słownictwo („poza EOG" vs „na terytorium innego niż Polska kraju EOG"), nie brak w indeksie.
- Decyzja D-127 (dawniej mylnie D-123): bez reindeksu PKOBP; brak wpisu w open-questions (reindeks niepotrzebny).

## AG-01 — zrobione (v2, follow-up właściciela: LLM poza ścieżką krytyczną)
- v1 (LLM na każdym search, +3,5 s) odrzucone — sprzeczne z celem latencji (#231).
- `query_text.py`: deterministyczna normalizacja zawsze (liczby słownie → cyfry, „4,99 zł", PLN→zł, procent→%); 0,003 ms/wywołanie.
- LLM (`normalize`, `query_normalize` skrócony, Haiku 5.5 bez reasoning, timeout 1,5 s, miękko → oryginał): tylko `style=voice` (przed retrievalem) albo drugi przebieg po 0 trafień. Follow-up z historią: jeden `standalone` (bez fallbacku).
- Trace/Debug: `trace.query_rewrite` {original_query, normalized_query, rewritten_query, llm_used, llm_reason, elapsed_ms, over_budget}; `timings_ms.rewrite` tylko gdy LLM użyty.
- Naprawa `NameError: debug` w `_answer` (błąd na `main`).
- Config: `QUERY_NORMALIZE_ENABLED`, `QUERY_REWRITE_SOFT_BUDGET_S` (1,5).

## Pomiar (2026-12-07, żywy :8000 tylko odczyt, mój kod nie na stosie)
- Typowe zapytanie (bez LLM): narzut normalizacji 0,003 ms; search ≈1,6 s (bez zmian — brak wywołania LLM).
- Model: gemini-3.8-flash ma reasoning obowiązkowy (1,6 s minimal / ~4 s domyślnie) → timeout 1 s zawsze padał; Haiku 5.5 bez reasoning ≈0,9–1,1 s (gpt-5-nano ≈0,8–0,9 s, niewybrany).
- id 3: pass 1 = 0 trafień (1,3 s) → LLM ≈1,0 s → pass 2 = 1 trafienie (2,1 s). Zapytania z 0 trafień płacą ≈ +1 s LLM + drugi przebieg.
- 1 z 3 prób LLM przy timeoucie 1,0 s zwróciło None (graniczne) → stąd 1,5 s.

## Weryfikacja
- `pytest` 709 pass / 33 skip; ruff, mypy czyste. Testy: `test_query_text.py`, `test_ag01_query_normalize.py`.
- Koszt smoke łącznie z v1: ≈ <0,03 USD (szacunek, nie z rachunku).
- Nie zweryfikowano: pełny stos z nowym kodem (wiring tylko testy z fake), ścieżka `style=voice` end-to-end, wpływ na golden/bench (właściciel); case `colloquial` z grupy `banki-toip` — 403 dla mojego klucza.

## 2026-12-09 — merge origin/main (#231 warm-up/keepalive)
- Konflikty: `answer_api.py` (wzięto wersję main: `debug=debug`, keyword-only), `search_api.py` (pętla dwóch przebiegów AG-01 + `p_yes_values` i `total_ms`/budżet z main), kanban (przerenderowany).
- Warm-up z #231 (`warmup.py`, `main.py`, `bm25.py`) nietknięty. `total_ms` obejmuje też ewentualny rewrite LLM.
- Właściciel zatwierdził Haiku 5.5 bez rozumowania (D-124).
- Testy po merge: 713 pass / 33 skip; ruff, mypy czyste.
