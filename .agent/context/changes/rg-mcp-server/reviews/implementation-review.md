# Implementation review — RG-mcp-server

## Zakres

- baza: merge-base `d8e74354fd5a5d9399cbcb29ceb4bf85697dea8b` (`origin/main`);
- diff: adapter `/mcp`, rejestracja, testy auth/ACL, dokumentacja i diagram;
- reviewer: jawny drugi przebieg w tej samej sesji, bez niezależnego subagenta.

## Wynik

**Approve.** Brak ustaleń wymagających decyzji review.

## Poprawność i bezpieczeństwo

- `/mcp` jest sklasyfikowane w obowiązkowym audycie tras jako `read`;
- auth korzysta z `require_api_key("read")`, więc nie ma cookie/local fallbacku;
- principal jest adaptowany serwerowo, a modele requestów mają `extra="forbid"`;
- `search()` i `answer()` zachowują wspólne ACL, rate limit, trace i błędy;
- błąd obcej grupy nie ujawnia zapytania ani klucza; mutacja pomijająca `scope`
  została wykryta przez test.

## Pokrycie planu

Kryteria frame pokryte testami i dokumentacją. Diagram ma źródło oraz HTML;
Archify validate/deliver/check/browser-check pass.

## Dowody

- Ruff check/format: pass;
- mypy `src`: 68 plików, pass;
- pytest: 779 passed, 36 skipped;
- build: sdist + wheel, pass.

## Ograniczenia informacyjne

- brak live smoke z zewnętrznym klientem MCP; kontrakt jest testowany przez
  rzeczywiste HTTP JSON-RPC w `TestClient`;
- transport jest celowo bezstanowy i składa SSE `/v1/answer` do jednego wyniku
  narzędzia; nie oferuje tokenowego streamingu MCP ani server-initiated features;
- diagram przeszedł bramki automatyczne, bez ręcznego przeglądu percepcyjnego.
