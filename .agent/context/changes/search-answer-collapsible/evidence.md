# evidence — search-answer-collapsible (iteracja 2026-12-06)

## Verification

| Gate | Result |
|------|--------|
| Vitest | 243 passed |
| tsc -b | pass |
| prettier (touched) | pass |
| pytest `test_chunk_get_acl` | 5 passed |
| pytest route_auth + contracts (subset) | 107 passed with chunk tests |
| ruff / mypy (changed) | pass |

## Regression table (new tests)

| Test | Behavior | Regression caught |
|------|----------|-------------------|
| `bm25KnnCompare` shared/disjoint | wspólne chunki + pozycja w drugiej liście | zła tabela porównawcza |
| `bm25KnnCompare` pad shorter | krótsza lista → „—” | crash / złe N |
| `sortTraceByScoreDesc` | RRF/Drex malejąco po score | zła kolejność diagnostyki |
| `SearchStageTrace` BM25‖kNN | jedna tabela side-by-side | powrót do osobnych list |
| `SearchStageTrace` lazy content | GET chunk po rozwinięciu | treść w trace / eager fetch |
| `ResultsList` details | sekcja + każdy dokument zwijany | utrata localStorage details |
| `test_get_chunk_*` ACL | własna grupa 200; cudza/brak sesji/nieistniejące → 401/404 bez treści | wyciek treści / 503 na miss |

## Abuse

Chunk innej grupy, brak Bearer przy włączonym AUTH, nieistniejące UUID — bez treści w body/logach.
