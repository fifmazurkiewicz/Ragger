# Implementation review — ING-03

**Reviewer:** bieżąca sesja (niezależny agent niedostępny — jawny drugi przebieg implementera)

**Verdict:** approve

## Zakres

- `structural_chunks`, lokalny `Chunk` zgodny ze spec SH-13
- Bez SQLite, endpointów, importu `ragger.contracts`

## Findings

| ID | Severity | Disposition |
|----|----------|-------------|
| — | — | Brak blokerów |

## Uwagi (nieblokujące)

- `page`/`page_end` dla tekstu heurystyka dopasowania linii do `pages`; w razie dryfu Doclinga warto test kontraktowy z mockiem stron.
- `MAX_TABLE_CHARS=8000` — uzgodnione z D-78; tuning możliwy w ING-07.

## Dowód

- `uv run ruff check .`, `mypy src`, `pytest` (13 passed lokalnie z korpusem PKO)