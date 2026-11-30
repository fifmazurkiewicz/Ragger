# Evidence

- Initial focused test red: ModuleNotFoundError ragger.rerank before implementation.
- Mock HTTP + API JSON/SSE tests: 15 passed.
- mypy src: clean after correcting pre-existing IDX-05 numeric narrowing.
- First full backend run: 195 passed, 25 skipped, one old trace-shape assertion
  failed because it lacked new optional trace fields; assertion updated.
- Graft structural index refreshed; traced search_events and SearchPipeline.

- Full backend with QDRANT_TEST_URL=http://127.0.0.1:16333: 218 passed,
  4 optional ingest tests skipped (before removing a duplicate empty-input test).
- Deliberate regression: replaced Cohere mapped order with first five input items;
  focused ranking test failed on first chunk ID. Source immediately restored.
- ruff check, mypy src and uv build passed. Full benchmark not run.
- IDX-05 degraded integration setup corrected: index with working mock embeddings,
  switch query embeddings to unavailable only after indexing (two tests).

- REV-001 fixed: docker compose --env-file /dev/null config, with synthetic
  COHERE_API_KEY override, asserted expected backend value. No real .env read.
- Archify validate/deliver/check/browser-check pass; Chrome required escalation.
  No manual visual inspection claimed; Viewer UI retains English fallback.

- Final full backend: 224 passed, 4 optional ingest skipped; ruff lint/format and
  mypy clean. Independent reviewer approved; 22 focused tests passed.
