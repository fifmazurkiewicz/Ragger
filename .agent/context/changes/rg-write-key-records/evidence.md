# Evidence

- `ruff check src tests`: PASS.
- `mypy src/ragger`: PASS, 67 source files.
- `pytest tests/test_records.py tests/test_auth07_catalog_acl.py -q`: 18 passed.
- Full backend `pytest -q`: 774 passed, 38 skipped.
- `.venv/bin/mypy` without arguments fails because this installed executable
  requires explicit targets despite repository configuration; source package
  check above passed.
