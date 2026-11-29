# QA-24 — sekrety nie trafiają do logów, API, eventów ani wyjść bench

Status: implementacja + testy gotowe, draft PR `feat/r0-qa24` → `main`.
Zaakceptowane przez koordynatora: plan i zakres (D-116, ryzyko „klucz poza .env” = wysoki).

## Plan
1. Wspólny helper `backend/tests/secret_leak.py`: syntetyczne sekrety, wykrywanie pełnej wartości i okien 12 znaków, przechwytywanie logów.
2. Backend: testy wycieków (logi/stdout, błędy API, SSE `event: error`, status joba, `/openapi.json`, 500).
3. Bench: testy `ragger-bench generate` z mock transportem (401, błąd sieci, zepsuta odpowiedź) — stdout/stderr, logi, pliki w katalogu bench.
4. Poprawić wycieki, jeśli testy je wykażą.

## Wynik — znalezione i naprawione wycieki
- `LOGGER.exception(...)` w `api/ingest.py` zapisywał pełny traceback z komunikatem wyjątku; komunikat z SDK/HTTP może zawierać klucz/DSN → log. Naprawa: `ragger/logging_safety.py` — fabryka rekordów logów (wszystkie loggery, także zewnętrzne) maskuje wartości każdego pola `SecretStr` z `Settings` (+ klucz z DSN) jako `[REDACTED]`, także w tracebackach; instalowana w `lifespan`.
- `langfuse_public_key` było zwykłym `str` (widoczne w `repr(Settings)`); teraz `SecretStr`.
- Dodano `ragger_api_key: SecretStr` (rezerwacja pod R3/AUTH; w `.env.example`) — żeby klucz API był już maskowany i testowalny.
- Bench: brak wycieku (raportów `run` jeszcze nie ma — QA-22).

## Dla codex (API-11 `/v1/search`) — TODO
Dodaj przypadki w `backend/tests/test_secret_leaks.py` (fixture `env`) z `assert_no_leak` z `secret_leak.py`:
- ciało błędów JSON (422/403/500) i zdarzenie SSE `event: error` z `/v1/search`,
- log bezpieczeństwa 403 (D-115) — bez treści zapytania i bez kluczy,
- wyjątek z providera/Qdrant z sekretem w komunikacie → odpowiedź i logi bez sekretu.
Gdy QA-22 doda raport `ragger-bench run`, dopisać jego wyjście do `bench/tests/test_secret_leaks.py`.

## Ograniczenia
- Graft MCP niedostępny (`npx @nanonets/graft` → permission denied); użyto `rg`.
- Sentry SDK jeszcze nie jest w projekcie: wychodzące eventy Sentry nie są testowane (brak kodu); do dopisania przy włączeniu SDK (allowlista metadanych).
- Incydent w trakcie prac: pierwsza wersja testu bench wysłała 1 realne żądanie do openrouter.ai z syntetycznym kluczem (nadpisany transport) — odrzucone 401, koszt 0, brak realnych danych; naprawione (transport wymuszany).
- Test dowodowo „czerwony” przed poprawką: 3 testy backendu padały (traceback w logach, repr Settings).

## Weryfikacja
- backend: `uv run pytest` 58 passed, 4 skipped; ruff check/format, mypy — OK
- bench: `uv run pytest` 112 passed; ruff, mypy — OK

## implementation-review (drugi przebieg, NIEniezależny — ta sama sesja)
- Fabryka rekordów jest globalna na czas `lifespan` i przywracana przy zamknięciu; przy zagnieżdżonych aplikacjach (testy) przywraca poprzednią — LIFO, OK.
- Maskowanie to dopasowanie dokładnej wartości (≥ 8 znaków): sekret zmodyfikowany (np. base64, URL-encoded) nie zostanie zamaskowany — ograniczenie, nie gwarancja; pierwsza linia obrony to nielogowanie sekretów.
- `record.args=None` po `getMessage()` — brak podwójnego formatowania; błąd formatowania w `getMessage` zachowuje się jak standardowo.
- Odpowiedzi API nie zawierały sekretów już wcześniej (komunikaty stałe); testy to utrwalają.

## CI
- Gitleaks oznaczył syntetyczne sekrety w testach (generic-api-key). Rozwiązanie (po uwadze koordynatora): globalny `[allowlist]` (v8.24.3; `[[allowlists]]` dopiero od 8.25 — nie mieszać) poza blokiem toolkitu, **bez `paths`**, tylko regex całej fałszywej wartości z markerem `QA24synth`.
- Dowód negatywny (`gitleaks dir`, katalog tymczasowy): prawdziwie wyglądający klucz w `backend/tests/secret_leak.py` bez markera — wykryty; wartość z markerem — pominięta. Skan historii: no leaks.
- CI na PR #7: success (run 46293697372).
