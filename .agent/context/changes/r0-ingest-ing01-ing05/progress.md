# Progress — ING-01 + ING-05

## Stan

- [x] b632461 — API, SQLite, worker, SSE, memory index
- [x] Weryfikacja kontraktu R0 (`docs/r0-contracts.md`, ingest.openapi)
- [x] Review 2 poprawki chunkingu + worker `ChunkingError`
- [x] Push + CI PR #3 (po tym commicie)

## Dowód

- `tests/test_ingest_api.py`, `test_chunking_unit.py`
- 53 passed backend pytest (lokalnie z korpusem PKO)