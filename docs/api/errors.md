# Kody błędów `/v1` (RG-ERROR-CONTRACT)

Zamknięty katalog dla powierzchni SimplyBota: `POST /v1/search`, `POST /v1/answer`, `GET /v1/chunks/{id}`.
Ciało błędu: `{"error": <kod>, "detail"?: str, "trace_id": str}`; nagłówek `X-Trace-Id` = `trace_id`
(poza nieznaną trasą i złą metodą). Błędy nigdy nie odbijają wejścia. Nowy kod to zmiana zgodna wstecz
(`versioning.md`, reguła 1) — trzeba go dopisać do `ERROR_CATALOG` (`backend/src/ragger/api/errors.py`)
i do tej tabeli; `backend/tests/test_error_contract.py` pilnuje obu.

| Kod | Status | Znaczenie dla bota | Ponowić? |
|---|---|---|---|
| `invalid_request` | 422 | Złe ciało/parametry (niepoprawny JSON, `top_k` > 30, brak `query`). | Nie |
| `invalid_scope` | 400 | `scope` źle zbudowany (np. zły `doc_id`). | Nie |
| `invalid_api_key` | 401 | Brak, nieznany, unieważniony lub wygasły klucz (nie do odróżnienia). | Nie |
| `invalid_session` | 401 | Cookie sesji jest nieznane lub wygasło; odpowiedź kasuje cookie. | Nie |
| `insufficient_scope` | 403 | Klucz bez zakresu `read`. | Nie |
| `forbidden_group` | 403 | `scope.group_ids` zawiera grupę spoza klucza (bez cichego pomijania). | Nie |
| `not_found` | 404 | Chunk nie istnieje albo poza uprawnieniami (bez rozróżnienia). | Nie |
| `conversation_not_found` | 404 | Nieznana lub cudza rozmowa. | Nie |
| `method_not_allowed` | 405 | Zła metoda HTTP. | Nie |
| `not_acceptable` | 406 | `Accept` inny niż `application/json` / `text/event-stream`. | Nie |
| `rate_limited` | 429 | Limit klucza lub nieudanych uwierzytelnień; **`Retry-After`** (s, całkowite ≥ 1). | Tak, po `Retry-After` |
| `budget_exceeded` | 429 | Dzienny budżet kosztu klucza (UTC) wyczerpany; **`Retry-After`** do północy UTC. | Tak, po `Retry-After` |
| `index_unavailable` | 503 | Indeks (Qdrant) niedostępny — to awaria, nie „brak wiedzy”. | Tak, z odstępem |
| `auth_unavailable` | 503 | Serwer bez konfiguracji uwierzytelniania. | Nie |

**Brak wiedzy to nie błąd:** `200` z `abstain: true` i pustymi `results`.

## Tryb awaryjny (`degraded`)

Odpowiedź `200` z niepustym `degraded` oznacza pominięty lub zastąpiony etap; wyniki są nadal poprawne, ale
gorszej jakości. Zamknięta lista w `/v1/search`: `embedding_unavailable`, `drex_skipped`,
`gemini_decisions_skipped`, `rerank_skipped`. `/v1/answer` dodaje `answer_unavailable`, `answer_timeout`,
`grounding_skipped`. Klient traktuje nieznaną wartość jako degradację, nie jako błąd.

## Limity użycia (RG-rate-limits-quotas)

Dwa niezależne limity na klucz API, oba kończą się `429` z `Retry-After` (s, ≥ 1):
- **zapytania na minutę** (`rate_limit_per_minute` klucza, okno przesuwne) → `rate_limited`;
- **dzienny budżet kosztu** (`RAGGER_DAILY_COST_BUDGET_USD`, USD, doba UTC; `0` = brak) → `budget_exceeded`,
  `Retry-After` do północy UTC. Koszt pochodzi z odpowiedzi dostawców LLM (`usage.cost`) i jest zapisywany po
  żądaniu `/v1/search` i `/v1/answer` w tabeli `key_usage` (liczby, bez treści). Żądanie, które przekroczy budżet,
  kończy się normalnie; blokada obowiązuje od następnego. Limity jednego klucza nie wpływają na inne.
