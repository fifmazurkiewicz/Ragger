# Implementation review — QA-06 + QA-07

**Werdykt:** PASS (drugi przejście w tej samej sesji — niezależny recenzent niedostępny)

## Zakres planu

- [x] Ślad dowodu per evidence + `lost_at`
- [x] Lejek zagregowany w raporcie md/json
- [x] Etapy R1 opcjonalne (drex/rerank) bez zmiany backendu
- [x] MRR, nDCG@10, drex filter precision (gdy `rrf_pool` / odrzucenia)
- [x] Latencja p50/p95, koszt z opcjonalnych pól
- [x] Testy offline (241 passed)

## Uwagi (informacyjne)

- `cited` pozostaje `null`, dopóki API nie zwróci flagi lub `/answer` (R2).
- Precyzja filtra Drex wymaga `p_yes` na odrzuconych kandydatach (`rrf_pool`).

## Dowód

- `cd bench && uv run pytest -q` → 241 passed, 1 skipped
- `uv run ruff check src tests` → clean