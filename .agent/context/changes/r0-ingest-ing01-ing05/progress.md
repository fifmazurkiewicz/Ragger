# Progress — ING-01 + ING-05 (upload, kolejka, joby, SSE, metadane chunków)

## Zakres

- POST/GET ingest API wg `docs/api/ingest.openapi.yaml`
- SQLite `documents` + `ingest_jobs`, zapis PDF `{uuid}.pdf` pod `RAGGER_DATA_DIR`
- Kolejka in-process + worker poza pętlą zdarzeń (`ingest_pdf` → `structural_chunks` → `ChunkIndexer`)
- SSE snapshot / zmiany / terminal / heartbeat
- GET chunków z indeksu fake (bez Qdrant); idempotentny retry indeksowania (ING-05)
- Testy API + workera (uszkodzony PDF → `failed`, job trwa)

## Stan

- [x] Implementacja modułów storage/db/worker/API
- [x] Testy `test_ingest_api.py`
- [x] Lint, mypy, pytest (44 passed)
- [x] implementation-review, roadmap, Kanban