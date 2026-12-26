# Ragger — reguła ACL (kanoniczna)

Status: obowiązuje od F2 (2026-12-01). Jedno źródło reguły dostępu dla
`/v1/search`, `/v1/answer`, katalogu `/v1/documents` (lista, szczegóły, chunki,
ślad ingestu, kosz) i uploadu. Kod: `backend/src/ragger/auth/acl.py` (+ filtr
Qdrant `qdrant.acl_filter`). Inne dokumenty odsyłają tutaj zamiast powtarzać regułę.

## Kto co widzi

| Wywołujący | Jak rozpoznany | Widzi |
|---|---|---|
| Sesja użytkownika | cookie `ragger_session`, **bez** nagłówka `Authorization` | swój katalog prywatny (zakres `user:<user_id>`) **+** grupy swoich członkostw |
| Sesja konta z rolą `admin` | jak wyżej, `users.role = admin` | **odczyt** wszystkich grup + swój katalog prywatny (D-150); zapis i usuwanie według członkostw |
| Klucz API | `Authorization: Bearer <klucz>` | **tylko** grupy klucza; brak katalogu prywatnego, brak `owner_id` |
| Sesja administratora developerskiego | cookie `ragger_session` równe skonfigurowanemu `admin_session_secret` z `/v1/admin/login` | dostęp bez filtra właściciela i grup; widoczność jak dla każdego (niżej) |
| Lokalne R0 | brak `api_keys` (bez pieprzu) — tryb jednego właściciela | dokumenty właściciela `local` |

- Nagłówek Bearer zawsze decyduje: zły klucz → 401, bez powrotu do cookie.
- Rola `admin` na zwykłym koncie (D-150) daje przy odczycie (`/v1/search`,
  `/v1/answer`, MCP, katalog, chunki, joby) wszystkie istniejące grupy, bez
  członkostwa. Cudze katalogi prywatne (`user:<id>`) i dokumenty bez grup zostają
  niewidoczne, a upload, odpinanie, kosz i usuwanie nadal wymagają członkostwa.
  Sesja developerska z `/v1/admin/login` nie ma filtra właściciela i grup.
- Widoczność w search/answer jest wspólna dla wszystkich, także obu rodzajów
  admina: dokumenty z kosza (D-61) i niepublikowane warstwy analizy (D-148) nie
  wracają, a `scope` (w tym `scope.metadata`) zawęża wynik.
- Grupy sesji liczone są przy każdym żądaniu (zmiana członkostwa działa od razu).
- Dokument jest widoczny, gdy jego `group_ids` przecinają grupy wywołującego
  (albo `owner_id` = `local` w trybie lokalnym). Dokument z zakresem `user:<id>`
  widzi wyłącznie sesja tego użytkownika.
- `scope.group_ids` / `scope.doc_ids` w search/answer i filtr `target` w katalogu
  tylko **zawężają** ten zbiór, nigdy go nie rozszerzają. `owner_id` z body → 400.

## Zarządzanie grupami przez aplikację (D-135)

Klucz ze scope `groups` (nadawany jawnie w admin keys; bez niego 403 `insufficient_scope`) zarządza własnymi
grupami: `GET/POST /v1/groups`, `DELETE /v1/groups/{group_id}`. `POST` tworzy grupę i przypina ją do klucza
(limit 100 grup na klucz → 409 `group_limit_exceeded`). Cudza lub nieistniejąca grupa w `DELETE` → 404
`group_not_found` (nie ujawnia istnienia). Usunięcie grupy (także admin: `DELETE /v1/admin/groups/{id}`) trwale
usuwa wszystkie dokumenty z tą grupą (również współdzielone z innymi grupami — inaczej ponowne użycie sluga
dałoby dostęp do starych danych), ich chunki z Qdranta i przypisania; zdarzenia `group_created`/`group_deleted`
trafiają do tabeli `group_audit` (bez treści).

## Odmowa — tak samo dla sesji i klucza

| Sytuacja | Odpowiedź | Log `ragger.security` |
|---|---|---|
| `scope.group_ids` w `/v1/search` lub `/v1/answer` zawiera grupę spoza wywołującego (także cudzy `user:<id>`) | 403 `forbidden_group`, przed retrievalem, LLM i startem SSE | `forbidden_group` |
| Upload (`POST /v1/documents`) do grupy spoza wywołującego (`target=group:…`, `group_id`) | 403 `target_forbidden`, przed zapisem pliku | `forbidden_group` |
| Upload `target=owner` kluczem API | 403 `target_forbidden` (klucz nie ma katalogu prywatnego) | — (to nie grupa) |
| Cudzy dokument w katalogu (`GET/PUT/DELETE /v1/documents/{doc_id}` także `?purge=true`, `/chunks`, `/ingest`, `/restore`) | 404 `not_found` — istnienie dokumentu nie jest ujawniane | — |
| Job cudzego dokumentu (`GET /v1/jobs/{job_id}`, `/events`, `/cancel`) | 404 `not_found` — job jest widoczny, gdy jego dokument (wyjątek: dokument bez grup, niżej) | — |
| Cudzy `doc_id` w `scope.doc_ids` search/answer | odfiltrowany: pusty wynik / abstain | — |
| Lista katalogu | pokazuje tylko widoczne dokumenty; klucz z `target=my` → pusta lista | — |

Rekord logu ma wyłącznie pola z allowlisty (`SecurityLog`): `event`,
`principal_kind` (`user` / `api_key` / `local` / `admin`), `principal_id` (id użytkownika lub
klucza), `requested_group_id`, `trace_id` — bez zapytania, treści dokumentów,
sekretów i nagłówków. Przy uploadzie `trace_id` jest generowany tylko do korelacji
logów (odpowiedź `target_forbidden` go nie zwraca). Kody 403 różnią się celowo:
`forbidden_group` dotyczy odczytu (zakres zapytania), `target_forbidden` — miejsca
zapisu (obejmuje też `owner` dla klucza).

Tryb lokalny R0 jest otwarty (jeden właściciel, bez kont): upload do dowolnej grupy
nie jest tam sprawdzany, a `scope.group_ids` w search/answer daje 403, bo właściciel
`local` nie trzyma grup.

`POST /v1/records` zapisuje rekordy pod stabilnym `owner_id` principalu klucza
API (`key_id`), przypisuje im grupy tego klucza i rozwiązuje `external_id` w
przestrzeni tego właściciela. Dwa klucze mogą użyć tego samego `external_id`;
upsert i dedup pozostają od siebie odizolowane. Rekord widzą wyłącznie klucze
mające wspólną grupę; katalog i wyszukiwanie egzekwują tę samą regułę ACL.
W trybie lokalnym bez skonfigurowanych kluczy principal ma właściciela `local`,
więc zachowuje zgodność z lokalnym R0. Job rekordu pozostaje widoczny dla jego
wywołującego, a status nie zawiera treści. Po powrocie z trybu z kluczami do
lokalnego dokumenty `user:<id>` są dla `local` niewidoczne (także
DELETE/purge/restore → 404) — sprzątanie przez CLI/bazę.

## Dowody (testy)

- `tests/test_acl_rule.py` — ta sama odmowa i ten sam log dla sesji i klucza w
  search, answer i uploadzie; katalog prywatny tylko dla swojej sesji; macierz
  widoczności katalogu.
- `tests/test_auth07_acl_isolation.py`, `tests/test_session_acl.py` — izolacja
  kluczy i sesji w search/answer; odczyt konta z rolą `admin` (D-150).
- `tests/test_admin_visibility_qdrant.py` — admin (sekret i konto) w search/answer
  nie widzi kosza ani ukrytej warstwy, `scope.metadata` działa (prawdziwy Qdrant).
- `tests/test_auth07_catalog_acl.py`, `tests/test_session_catalog_acl.py` — katalog
  i upload (404 dla cudzych dokumentów i ich jobów, także kosz/restore/purge;
  `target_forbidden`); job rekordu nadal czytelny dla wywołującego.
- `tests/test_qdrant.py::test_acl_real_qdrant`, `tests/test_auth07_answer_qdrant.py` —
  filtr na prawdziwym Qdrant (`QDRANT_TEST_URL`).
- `tests/test_auth07_answer_qdrant.py::test_answer_real_qdrant_isolates_two_groups` —
  dwa klucze widzą swoje prywatne dane i dokument wspólny w `/v1/search` oraz
  `/v1/answer`; treść dokumentu obcej grupy nie trafia do wyniku ani promptu,
  wskazanie obcej grupy daje 403, a obcego `doc_id` pusty wynik.
- `tests/test_auth07_catalog_acl.py` i `tests/test_records.py` — katalog odrzuca
  cudze dokumenty jako 404, a rekordy `/v1/records` mają izolowany
  `external_id`, owner i grupy pomiędzy dwoma kluczami.
