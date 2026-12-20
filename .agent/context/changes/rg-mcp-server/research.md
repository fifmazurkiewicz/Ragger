# Research

- `search_api.search` i `answer_api._answer` są kompletnymi handlerami z ACL.
- `search_api.get_principal` rozwiązuje Bearer/session/local; MCP ma wymagać Bearera.
- Oficjalny SDK MCP montowany w FastAPI wymaga osobnego lifecycle i token verifiera;
  Ragger ma już `ApiKeyService`, rate limit i scopes.
- Streamable HTTP zastąpił SSE jako zalecany transport; adapter będzie stateless.
- Graft niedostępny (`Permission denied`), użyto dokumentacji i `rg`.
