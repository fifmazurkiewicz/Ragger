# Kontrakt `/v1` — wersjonowanie i deprekacja (RG-contract-v1)

Zamrożony kontrakt: `POST /v1/search`, `POST /v1/answer`, `GET /v1/chunks/{chunk_id}`.
Współdzielony z SimplyBotem (pin: `SimplyBot/services/bot-core/contracts/search.openapi.yaml`,
ADR 0002). Klient wie z góry o każdej zmianie.

## Źródła prawdy

| Plik | Rola |
|---|---|
| `docs/api/search.openapi.yaml` | Opis kontraktu dla ludzi i dla SimplyBota (kopiowany do pinu). |
| `docs/api/analyze-reindex.openapi.yaml` | Robocza specyfikacja sesji „Analizuj i reindeksuj” (D-148), bez implementacji; po wdrożeniu wchodzi do `search.openapi.yaml` jako 3.3.0. |
| `docs/api/v1-baseline.json` | Zamrożona, maszynowa migawka schematów żądań/odpowiedzi trzech operacji, w tym `/v1/answer` (SSE: `fragments`, `token`, `answer`, `done`). |
| `docs/api/sse-snapshot.json` | Migawka zdarzeń SSE `/v1/search` (kolejność zdarzeń i klucze ramek, tryb normalny i awaryjny). SimplyBot kopiuje ją do swojego testu; klucz z migawki nie może zniknąć, nowe są dozwolone. Odświeżenie: `RAGGER_UPDATE_SSE_SNAPSHOT=1 uv run pytest tests/test_contract_responses.py`. |
| `backend/tests/test_contract_responses.py` | Żywe odpowiedzi `/v1/search` (JSON, SSE, błędy, tryby awaryjne) walidowane względem `search.openapi.yaml`. |
| `backend/tests/test_v1_compat.py` | Test w CI: OpenAPI z FastAPI vs baseline. Zmiana łamiąca = czerwone CI. |

## Reguły

1. **Zgodne wstecz** (podbicie minor `info.version`, bez nowej wersji URL): nowe pole opcjonalne w żądaniu,
   nowe pole w odpowiedzi, nowy opcjonalny parametr zapytania, nowa wartość `degraded`/`stage`, nowy kod błędu,
   luźniejsze limity. Klient ignoruje nieznane pola i traktuje nieznane wartości enum jako degradację.
2. **Łamiące** (wymagają `/v2` albo skoordynowanego wydania z SimplyBotem, major): usunięcie lub zmiana nazwy pola,
   opcjonalne → wymagane, zaostrzenie limitów (`query` 2000, `top_k` 30, scope), zmiana typu, zmiana schematu auth
   (Bearer), zmiana znaczenia kodu statusu lub `abstain`/`query_class`, usunięcie kodu odpowiedzi.
3. **Deprekacja:** pole/operacja jest najpierw oznaczana `deprecated: true` z datą i zamiennikiem w
   `search.openapi.yaml` oraz wpisem w `docs/vision.md`; działa bez zmian co najmniej jedno wydanie SimplyBota
   i nie krócej niż 90 dni od ogłoszenia. Usunięcie dopiero w `/v2`; `/v1` działa równolegle (reguła 3 pinu).
4. **Pin SimplyBota** zmienia się tylko przez skopiowanie pliku Raggera (lista kontrolna w nagłówku pinu).

## Procedura zmiany `/v1`

1. Sklasyfikuj zmianę (reguły 1–2). Łamiąca → stop, uzgodnij plan z SimplyBotem.
2. Zaktualizuj kod, `search.openapi.yaml` (minor `info.version`) i uruchom
   `RAGGER_UPDATE_V1_BASELINE=1 uv run pytest tests/test_v1_compat.py` — odśwież baseline **tylko** po zmianie
   zgodnej; diff `v1-baseline.json` jest częścią przeglądu PR.
3. W opisie PR podaj kartę SimplyBota, która zmianę konsumuje.

Test wykrywa: usunięte pola/odpowiedzi/operacje, zmiany typów, zaostrzone limity (`max*`, `min*`), usunięte wartości
enum, nowe pola wymagane w żądaniu, utratę gwarantowanych pól odpowiedzi, odrzucanie dotąd dozwolonych pól.
Nie wykrywa zmian semantyki bez zmiany schematu — te przechodzą przegląd (reguła 2, `abstain`/`query_class`).

## Zarządzanie zmianami (RG-CONTRACT-GOVERNANCE)

- **Kto zatwierdza:** zmianę zgodną wstecz zatwierdza przegląd PR Raggera; łamiącą (reguła 2) wyłącznie
  koordynator wspólnie z właścicielem SimplyBota, przed implementacją.
- **Changelog:** `docs/api/CHANGELOG.md`. Każda zmiana `v1-baseline.json` = nowy wpis (wersja, opis, `baseline:` z
  hashem migawki) + podbicie `info.version` w `search.openapi.yaml`. Pilnuje tego `test_contract_governance.py`.
- **Klient SimplyBot:** `docs/api/consumers/simplybot.json` wylicza pola, których używa
  `bot_core/ragger_client.py`; test sprawdza, że baseline je nadal gwarantuje (wymagane, typy, wartości
  `query_class`). Zmiana klienta SimplyBota w tym zakresie wymaga aktualizacji tego pliku w tym samym cyklu
  (pin kontraktu po stronie SimplyBota — ADR 0002).
- **Migawka nie ukrywa pól:** nazwy pól (np. `title`) są częścią migawki; odfiltrowywane są tylko adnotacje prozy.
- Nie wykrywamy zmian semantyki bez zmiany schematu — przegląd (reguła 2).
