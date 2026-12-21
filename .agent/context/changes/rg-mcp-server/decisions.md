# Decisions

1. Endpoint `/mcp` realizuje bezstanowy MCP JSON-RPC i używa istniejącego FastAPI.
2. Auth to istniejący Bearer read-scope; brak cookie/local fallbacku dla MCP.
3. Argumenty narzędzi są walidowane modelami `SearchRequest` / `AnswerRequest`.
4. Błędy REST są mapowane na błąd narzędzia bez ujawniania cudzych danych.
