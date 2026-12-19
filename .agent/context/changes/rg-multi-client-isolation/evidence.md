# Evidence

- `ruff check src tests`: PASS.
- `mypy src/ragger`: PASS, 67 source files.
- Focused catalog/record/answer tests without Qdrant: 18 passed, 1 skipped.
- Real Qdrant v1.16.3 on dedicated `127.0.0.1:26334`:
  `QDRANT_TEST_URL=http://127.0.0.1:26334 .venv/bin/pytest
  tests/test_auth07_answer_qdrant.py -q`: 1 passed.
- Full backend `pytest -q` without a global QDRANT_TEST_URL: 774 passed,
  38 skipped.
- Full pytest with QDRANT_TEST_URL globally set is not a supported invocation:
  unmarked tests use the app's separate local Qdrant configuration and 34
  failed to connect. The marked integration test passed separately as above.
