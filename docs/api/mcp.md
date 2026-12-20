# MCP (`/mcp`)

Ragger udostępnia bezstanowy transport MCP Streamable HTTP pod `POST /mcp`.
Obsługiwane metody JSON-RPC 2.0: `initialize`, `notifications/initialized`,
`tools/list` i `tools/call`. Serwer publikuje dokładnie dwa narzędzia:

- `search` — argumenty jak `SearchRequest`, wynik istniejącego `/v1/search`;
- `answer` — argumenty jak `AnswerRequest`, zdarzenia istniejącego `/v1/answer`
  złożone w `structuredContent` (`fragments`, `answer`, `done`).

Każde żądanie wymaga `Authorization: Bearer <klucz>` ze scope `read`. Adapter
uwierzytelnia klucz przez ten sam `ApiKeyService`, przekazuje ten sam principal do
istniejących handlerów i nie przyjmuje `owner_id` ani grup jako tożsamości.
`scope` może tylko zawężać grupy klucza; obca grupa zwraca `isError: true` z
`forbidden_group`. Rate limit klucza obowiązuje także MCP.

Przykład wywołania narzędzia:

```json
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"search","arguments":{"query":"opłata za konto","scope":{"group_ids":["simplybot"]}}}}
```

Transport jest bezstanowy: brak `Mcp-Session-Id`, server-initiated sampling,
resources i prompts. Nie należy przekazywać klucza w argumentach narzędzia.
