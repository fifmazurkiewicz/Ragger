# Evidence

## TDD i regresje

| Test | Zachowanie | Regresja |
|---|---|---|
| `test_mcp_requires_read_bearer_and_lists_only_search_and_answer` | read Bearer, initialize i tylko dwa narzędzia | MCP otwarty albo szersza powierzchnia |
| `test_mcp_search_uses_existing_handler_and_preserves_group_isolation` | search dziedziczy ACL | obca grupa widoczna przez MCP |
| `test_mcp_answer_returns_existing_answer_events` | answer zwraca uziemioną odpowiedź i źródła | osobny, rozjechany pipeline MCP |
| `test_mcp_rejects_unknown_methods_tools_and_identity_fields` | fail-closed dla metod, narzędzi i `owner_id` | poszerzenie uprawnień z body |

Pierwszy przebieg: 4 FAIL (404, brak endpointu). Po implementacji: 4 pass.
Mutacja usuwająca `scope` przed handlerem: test izolacji FAIL (`isError=False`),
po przywróceniu pass.

Skupione bramki: Ruff pass, mypy pass, 32 passed / 2 skipped dla MCP,
search auth i answer API.

Pełne bramki: Ruff check pass, format check 156 plików, mypy `src` 68 plików,
pytest 779 passed / 36 skipped, `uv build` sdist + wheel pass. Pierwszy pełny
pytest wykrył niesklasyfikowaną trasę `/mcp`; po dodaniu do audytu `read` pełny
przebieg jest zielony. `mypy src tests` nie jest bramką repo i ujawnił istniejące
błędy typowania historycznych testów; właściwa komenda CI to `mypy src`.

## Diagram

`docs/architecture/mcp-boundary.architecture.json` →
`docs/architecture/mcp-boundary.html`: Archify showcase validate, deliver, strict
check i browser-check pass. Bez ręcznego przeglądu percepcyjnego; automat wskazał
jeden czytelny, lecz trzyzakrętowy odcinek MCP → answer jako rekomendację oględzin.

## Merge origin/main — 2026-12-20

- `git diff --name-only --diff-filter=U`: pusto; brak znaczników konfliktu.
- MCP ma wersję kontraktu `1.2.0`, ponad `1.1.0` z `main`; baseline `/v1`
  pozostaje `f9c791f284d0`, bo osobny `/mcp` nie zmienia odpowiedzi `/v1`.
- `pytest tests/test_mcp_api.py tests/test_route_auth_audit.py
  tests/test_contract_governance.py tests/test_v1_compat.py -q`: 100 passed.
- `ruff check src tests`: pass.
- `mypy src/ragger`: pass, 72 pliki.
