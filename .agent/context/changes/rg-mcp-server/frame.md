# RG-mcp-server

## Cel

Udostępnić `search` i `answer` klientom MCP przez bezstanowy HTTP JSON-RPC,
z tym samym kluczem Bearer, ACL i handlerami co `/v1/search` i `/v1/answer`.

## Kryteria

- `tools/list` publikuje wyłącznie `search` i `answer`;
- `tools/call` uwierzytelnia istniejącym Bearerem i nie przyjmuje tożsamości z body;
- scope obcej grupy kończy się odmową identyczną jak REST;
- adapter wywołuje istniejące handlery, bez drugiego pipeline'u;
- draft PR do `main`, bez merge.
