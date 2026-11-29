# Dowody — QA-05

## Weryfikacja

```bash
cd bench && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q
```

Wynik lokalny (2026-11-29, po REV-01…09): ruff OK, mypy OK, **233 passed, 1 skipped**
pytest w `bench/` (skip: `test_golden_v1_all_quotes_on_cached_pages` bez cache stron).
`test_match.py`: **103** parametryzowane smoke golden-v1 + fixture Docling + brzegi.

## Regresje (tabela)

| Test | Zachowanie | Regresja |
|---|---|---|
| `test_hit_on_full_page_chunk` | trafienie przy pełnym tekście strony w chunku | brak normalizacji / strony |
| `test_table_pipe_normalization` | cytaty z `\|` w tabeli | separator tabeli nie traktowany jak spacja |
| `test_page_end_span_accepts_evidence_page` | strona dowodu w zakresie chunka | ignorowanie `page_end` |
| `test_quote_split_across_chunks_*` | rozdzielony cytat nie trafia w jeden chunk | fałszywy hit na części cytatu |
| `test_golden_v1_quote_in_synthetic_fragment` | każdy dowód golden-v1 | regresja w `contains_quote` dla realnych cytatów |

## Lematy

Dopasowanie cytatu używa tej samej normalizacji co walidator strony (D-107).
Lematyzacja spaCy (quality-vision §2 / ING-04) poza tym PR — chunki API zwracają
surowy markdown (kontrakt R0).