# Podłączenie nowej aplikacji do Raggera w 10 minut (RG-client-onboarding)

Dla zespołu klienta (np. SimplyBot), który ma już działający Ragger i dostęp administratora do serwera.
Kontrakt: `docs/api/search.openapi.yaml`, zasady wersji: `docs/api/versioning.md` (jeśli jest na Twojej gałęzi),
kanał głosowy: `docs/api/voice-channel.md`, indeksowanie: `docs/ingest-api.md`, ACL: `docs/acl.md`.

## Checklista

- [ ] 1. Serwer ma ustawiony `RAGGER_API_KEY_PEPPER` (≥ 32 znaki, tylko lokalnie, poza repo).
- [ ] 2. Grupa dokumentów i aplikacja założone (krok 1–2).
- [ ] 3. Klucz `read` (i opcjonalnie osobny `write`) wydany i zapisany **po stronie klienta w menedżerze sekretów**.
- [ ] 4. Dokumenty nadane grupie (krok 4); bez tego klucz widzi 0 trafień.
- [ ] 5. Pierwsze zapytanie zwraca `200` z fragmentami (krok 5).
- [ ] 6. Klient obsługuje `401`/`403`/`429`/`503`, `abstain` i `degraded` (krok 6).
- [ ] 7. Plan rotacji klucza uzgodniony (krok 7).

## Kroki (na serwerze, katalog `backend/`)

1. **Grupa** — zbiór dokumentów, który aplikacja ma widzieć:
   ```
   uv run ragger-admin group create "Bank A" --slug bank-a
   ```
2. **Aplikacja** powiązana z grupą:
   ```
   uv run ragger-admin app create "Bank A app" --group bank-a
   ```
3. **Klucz** — wypisany raz, nigdy w logach ani w czacie; przekaż go właścicielowi aplikacji kanałem na sekrety:
   ```
   uv run ragger-admin key create --app "Bank A app" --group bank-a --scope read --rate-limit 60
   ```
   Lokalnie, kluczem ze stabilnego `RAGGER_API_KEY` z `.env` (zamiast `key create`): scope ustawia `RAGGER_API_KEY_SCOPES`
   (domyślnie `read,write`; do tworzenia grup przez `/v1/groups` — `read,write,groups`; zob. `docs/development.md`).
   Zasada najmniejszych uprawnień: `read` do zapytań; `write` (upload) tylko, jeśli klient sam wgrywa dokumenty.
4. **Dokumenty** — nadaj grupę korpusowi (bez ponownego embeddingu):
   ```
   uv run ragger-admin corpus grant --group bank-a
   ```
   Albo klient wgrywa sam kluczem `write`: `POST /v1/documents` z `group_id=bank-a` (`docs/ingest-api.md`).
   Klucz widzi **wyłącznie** grupy własne: cudza grupa w `scope` to `403`, a dokument spoza grup po prostu nie istnieje.

## Pierwsze wywołanie (krok 5)

```
curl -sS -X POST "$RAGGER_URL/v1/search" \
  -H "Authorization: Bearer $RAGGER_KEY" -H "Content-Type: application/json" \
  -d '{"query": "ile kosztuje wypłata z bankomatu za granicą", "scope": {"group_ids": ["bank-a"]}, "top_k": 5}'
```

Odpowiedź: `trace_id`, `query_class`, `abstain`, `degraded[]`, `results[]` (każdy: `doc_id`, `title`, `page`, `text`,
`score`, `source.label`). Nagłówek `X-Trace-Id` podawaj przy zgłoszeniach. Gotową odpowiedź z cytatami zwraca
`POST /v1/answer` (SSE; opis i kanał głosowy: `docs/api/voice-channel.md`). Szybki test: `SIMPLYBOT_API_KEY=… uv run python scripts/smoke_simplybot_search.py`
(wypisuje tylko liczbę trafień i id).

Klient, który sam przepisuje pytanie (SimplyBot, D-110), wywołuje `POST /v1/simplybot/search`: ten sam kontrakt,
ale Ragger nie przepisuje pytania drugi raz przez LLM (D-145).

## Obsługa błędów i limitów (krok 6)

| Status | Znaczenie | Co zrobić klient |
|---|---|---|
| `200`, `abstain: true`, `results: []` | Brak wiedzy — **to nie błąd** | Powiedz „nie mam informacji”, nie ponawiaj |
| `200`, `degraded` niepuste | Pominięty etap (np. `embedding_unavailable`, `rerank_skipped`); wyniki gorszej jakości | Użyj wyniku; opcjonalnie zaloguj |
| `400` / `422` | Zły `scope` / niepoprawne ciało (np. `top_k` > 30, puste `query`, nieznane pole) | Napraw żądanie, nie ponawiaj |
| `401` | Brak, zły, odwołany lub wygasły klucz | Nie ponawiaj; sprawdź klucz/rotację |
| `403` | Brak zakresu albo grupa spoza klucza | Nie ponawiaj; poproś admina o grupę |
| `406` | `Accept` inny niż `application/json`/`text/event-stream` | Popraw nagłówek |
| `429` | Limit zapytań klucza (`--rate-limit`, na minutę) lub 10 nieudanych uwierzytelnień/min na adres | Poczekaj **`Retry-After`** sekund, potem jedna próba; backoff |
| `503` | Indeks niedostępny | Ponów z odstępem; to awaria, nie „brak wiedzy” |

Zawsze: limit czasu po stronie klienta, brak automatycznych pętli ponowień poza `429`/`503`, brak logowania treści
zapytań i klucza.

## Rotacja i odwołanie (krok 7)

```
uv run ragger-admin key rotate KEY_ID --grace 300   # nowy klucz; stary działa jeszcze 300 s
uv run ragger-admin key revoke KEY_ID               # natychmiast
```
Klient wdraża nowy klucz w oknie `--grace`, po czym stary przestaje działać. Wyciek klucza = `revoke` od razu,
potem nowy `key create`. `key list` pokazuje identyfikatory (nie sekrety).

## Czego nie robić
Nie wysyłaj tożsamości w ciele żądania (nieznane pola są odrzucane; liczy się wyłącznie klucz), nie dziel jednego klucza między aplikacje,
nie wklejaj klucza do czatu, repo ani UI (przeglądarka nie powinna trzymać klucza `read`/`write`).
