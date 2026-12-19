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

## Diagram

`docs/architecture/mcp-boundary.architecture.json` →
`docs/architecture/mcp-boundary.html`: Archify showcase validate, deliver, strict
check i browser-check pass. Bez ręcznego przeglądu percepcyjnego; automat wskazał
jeden czytelny, lecz trzyzakrętowy odcinek MCP → answer jako rekomendację oględzin.
