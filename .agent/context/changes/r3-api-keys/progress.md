# R3 — AUTH-01 (schemat grup + api_keys) i AUTH-06 (klucze API per aplikacja)

Status: implementacja + testy + review (drugi przebieg) gotowe; draft PR.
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
