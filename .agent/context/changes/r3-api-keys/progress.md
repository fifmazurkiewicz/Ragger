# R3 — AUTH-01 (schemat grup + api_keys) i AUTH-06 (klucze API per aplikacja)

Status: implementacja + testy + review (drugi przebieg) gotowe; draft PR. Domknięcie luk (limit nieudanych prób, okno rotacji) — sekcja na końcu.
Zaakceptowane przez koordynatora: specyfikacja i plan poniżej (bez bramki właściciela).
Graft: MCP nie połączył się, `npx @nanonets/graft check` → „Permission denied”; orientacja
przez `rg` i lekturę `docs/r0-contracts.md`, `schema.sql`, `store.py`.

## Plan i decyzje

- Migracje: `PRAGMA user_version` (`db/migrations.py`): v1 = dotychczasowy `schema.sql`
  (baza sprzed wersjonowania z tabelą `documents` = v1), v2 = `contracts/auth_schema.sql`
  (`groups`, `api_keys`, `api_key_groups`; `IF NOT EXISTS`, bo serwer i CLI migrują równolegle).
  `users`/`memberships` — R4.
- Klucz `rgr_<key_id>.<secret>`: `key_id` 16 hex (publiczny uchwyt), secret 256 bit.
  Zapis: HMAC-SHA256(pieprz z `RAGGER_API_KEY_PEPPER`, cały klucz). Klucz ma wysoką entropię,
  więc szybki hash z pieprzem wystarcza (argon2 chroni hasła, nie losowe tokeny; brak nowej
  zależności). Pieprz < 32 znaków → `ConfigError` (fail closed). Pieprz nie jest w SQLite.
- Rotacja: nowy klucz (te same app/grupy/zakresy/limit, `rotated_from`) + odwołanie starego
  w jednej transakcji; bez okna łączonego (patrz otwarte kwestie).
- Rate limit per klucz: okno 60 s w pamięci procesu, `rate_limit_per_minute` w bazie
  (domyślnie 60). Kolejność odmów: nieznany/zły → odwołany → limit → zakres.
- Principal: `kind=api_key`, `id=key_id`, `owner_id=None` (klucz nie posiada dokumentów),
  `group_ids` z przypisania, `can_access()` = reguła ACL z `docs/r0-contracts.md`.
- Zależność FastAPI `require_api_key(scope)` (`X-API-Key`): 401 `invalid_api_key` (nieznany
  i odwołany nieodróżnialne), 403 `insufficient_scope`, 429 + `Retry-After`. **Nie podpięta** pod
  żadną trasę — to API-04 po API-11 (codex).
- CLI `ragger-admin` (`group create|list`, `key create|list|rotate|revoke`); klucz drukowany raz.

## Scenariusze ryzyka (wpływ/prawdop. do potwierdzenia przez właściciela)

| Scenariusz | Wpływ | Prawdop. | Test |
|---|---|---|---|
| Odwołany klucz nadal działa (utrata kontroli nad aplikacją) | wysoki | niskie | revoked → odmowa, rotacja unieważnia stary |
| Klucz bez zakresu `write` zapisuje; zły/nieznany klucz wchodzi (abuse) | wysoki | średnie | nieznany/zdeformowany/zły sekret/zły zakres → odmowa; HTTP 401/403 |
| Wyciek bazy ujawnia klucze albo klucz trafia do logów/odpowiedzi/listy CLI | wysoki | niskie | zrzut DB bez klucza/sekretu, inny pieprz nie weryfikuje, caplog + `list` bez klucza |
| Jedna aplikacja zalewa API (rate limit) i blokuje inne | średni | średnie | limit per klucz, inny klucz niezależny, odzysk po oknie |
| Migracja psuje istniejącą bazę ingestu | wysoki | niskie | baza user_version=0 z `documents` dostaje tabele auth, powtórzenie idempotentne |

## Weryfikacja

```text
backend: ruff check, ruff format --check, mypy src, pytest — 65 passed, 4 skipped
(w tym 19 nowych: tests/test_api_keys.py)
```

Helper QA-24 (`tests/secret_leak.py`, `logging_safety.py`) jest tylko na `feat/r2-sentry`,
nie w bazie `feat/r0-ui`; test „klucz nie trafia do logów” używa własnego sprawdzenia
fragmentów (sekret, jego 12-znakowy fragment). Po scaleniu QA-24: pieprz jest `SecretStr`,
więc `secret_values()` redaguje go automatycznie; dodać `RAGGER_API_KEY_PEPPER` do `SECRETS`.

## implementation-review (drugi przebieg, nie niezależny)

Sprawdzone: brak surowego klucza w DB/logach/CLI list; porównanie `compare_digest`; haszowanie
także dla nieznanego `key_id` (brak oracle czasowego po istnieniu id); rotacja atomowa;
FK `RESTRICT` blokuje usunięcie grupy z kluczami. Bez znalezisk blokujących.

## Otwarte kwestie

- Rate limit jest w pamięci procesu: przy wielu workerach/instancjach limit mnoży się; brak
  limitu na nieudane próby (brute force nieznanych kluczy — 256 bit, ale warto limit per IP w API-04).
- Brak okna łączonego przy rotacji (stary klucz odwołany od razu); dodać `--grace`, jeśli aplikacje
  nie wymienią klucza atomowo.
- `app.state.api_keys` i wymóg pieprza w lifespan — podpina API-04.
- Właściciel potwierdza oceny ryzyka z tabeli.

## Domknięcie luk AUTH-06 (2026-11-29)

Zaakceptowane przez koordynatora (plan i decyzje poniżej).

- **Limit nieudanych prób**: `FailureLimiter` — 10 nieudanych uwierzytelnień (nieznany/zdeformowany/odwołany
  klucz) na minutę per klient (`request.client.host`); po przekroczeniu 429 + `Retry-After` i **bez**
  sprawdzania klucza (brak sygnału dla zgadującego). Sukcesy, `insufficient_scope` i `rate_limited` nie liczą się.
  Testy: `test_failed_attempts_are_limited_per_client`, `test_successful_and_scope_denied_…`, `test_http_brute_force_gets_429`.
- **Okno przejściowe rotacji** (decyzja zamiast Q-xx): `rotate_key(grace_seconds)`; stary klucz dostaje
  `revoked_at` w przyszłości i działa do tego czasu. Domyślnie 300 s (`RAGGER_API_KEY_ROTATION_GRACE_SECONDS`),
  `--grace N` w CLI, `--grace 0` = poprzednie zachowanie; `revoke` kończy okno od razu; podwójna rotacja → None.
  Rekomendacja: 300 s wystarcza na restart aplikacji; wyższa wartość wydłuża ekspozycję wyciekniętego klucza.
  Testy: `test_rotation_grace_…`, `test_revoke_ends_grace_immediately`.
- **Znane ograniczenie**: oba limity w pamięci procesu (jeden worker w R3); restart zeruje, wiele workerów
  mnoży limit; za proxy potrzebne zaufane nagłówki (opisane w `docs/development.md`). Re-evaluacja: przy >1 workerze/instancji.
- `RAGGER_API_KEY_PEPPER` i `RAGGER_API_KEY_ROTATION_GRACE_SECONDS` w `.env.example`, `docs/development.md`.
- **Lista sekretów helpera QA-24**: helper (`tests/secret_leak.py`) istnieje tylko na `feat/r2-sentry`, nie w bazie tego
  brancha, a cudzego branchu nie edytuję. Pieprz to `SecretStr`, więc `secret_values()` go redaguje automatycznie;
  jawny wpis `RAGGER_API_KEY_PEPPER` w `SECRETS` do dodania po scaleniu QA-24 (otwarte).
- Weryfikacja: ruff check/format, mypy src czyste; pytest 70 passed, 4 skipped.
