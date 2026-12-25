# Changelog kontraktu `/v1`

Każda zmiana `docs/api/v1-baseline.json` wymaga nowego wpisu tutaj i podbicia `info.version` w
`search.openapi.yaml` (strażnik: `backend/tests/test_contract_governance.py`). Najnowszy wpis jest na górze
i zawiera znacznik `baseline: <12 znaków sha256>` aktualnej migawki.

## 3.2.2 — 2026-12-25
baseline: 721aecaf2884
- Zmiana zachowania bez zmiany schematów (RG-simplybot-rerank-skip, D-147): `POST /v1/simplybot/search` pomija
  rerank Cohere, gdy po Gemini Decisions jest mniej kandydatów niż `top_k` z requestu; kolejność wg p_yes Gemini
  Decisions, `stages.rerank` = null, `degraded` bez `rerank_skipped`. `/v1/search` bez zmian.

## 3.2.1 — 2026-12-25
baseline: 721aecaf2884
- Zmiana zachowania bez zmiany schematów (RG-simplybot-topk, D-146): `POST /v1/simplybot/search` z `top_k=N` zwraca
  do N trafień (limit kontraktu N ≤ 30, bez zmian). Dotąd rerank ucinał wynik do `rerank_top_n` (5), więc `top_k=10`
  dawało 5. Po filtrze Gemini Decisions (próg 0,55) może przejść mniej niż N. `/v1/search` bez zmian (domyślnie
  min(`top_k`, 5)).

## 3.2.0 — 2026-12-25
baseline: 721aecaf2884
- Zgodne wstecz (RG-simplybot-search, D-145): nowa operacja `POST /v1/simplybot/search` — kontrakt `/v1/search`
  (to samo żądanie i odpowiedź, autoryzacja, scope, ACL, limity), ale bez przepisywania/normalizacji pytania przez LLM,
  bo SimplyBot (D-110) już je przepisał. `/v1/search` bez zmian. SimplyBot po przełączeniu wywołuje nowy adres.

## 3.1.0 — 2026-12-22
baseline: 4158fa44e529
- Zgodne wstecz (RG-decision-threshold-setting, D-141): opcjonalne `pipeline.decision_threshold` (liczba 0–1,
  domyślnie 0,75) w `/v1/search` i `/v1/answer` — próg P(tak) filtra Gemini Decisions. Pominięte pole daje
  dotychczasowe zachowanie, więc SimplyBot (nie wysyła `pipeline`) działa bez zmian i nadal dostaje 0,75.
  Zdarzenie SSE `stage` etapu `gemini_decisions` niesie opcjonalne `threshold` (użyty próg). Wartość spoza 0–1 daje 422.

## 3.0.0 — 2026-12-22
baseline: 10b7a74d580b
- **ŁAMIĄCE** (RG-remove-drex, D-140): Drex Max usunięty, jedynym filtrem decyzji jest Gemini Decisions.
  Z żądania `/v1/search` i `/v1/answer` znikają: wartość `pipeline.decider: drex_max` i pole
  `pipeline.stages.drex` (oba dają teraz 422). Włącznikiem etapu jest `decider` (`gemini_decisions` | `none`).
  Zdarzenie SSE `stage` nie ma już wartości `drex`; przy `decider: none` wiersz `disabled` ma
  `stage: gemini_decisions`. Odpowiedzi poza tym bez zmian.
  SimplyBot (`ragger_client.py`) nie wysyła `pipeline`, więc nie wymaga zmian kodu; do skopiowania jest tylko
  pin `search.openapi.yaml`.
- Zmiana semantyki: AG-02 i AG-03 oceniają przez Gemini Decisions (próg 0,75 bez zmian).
- `admin.openapi.yaml` 0.3.0: usunięty prompt `drex_noul` (migracja 18 kasuje jego nadpisanie).

## 2.4.0 — 2026-12-22
baseline: 75ce94557970
- Zgodne wstecz (RG-admin-log-stream, D-139): każda odpowiedź ma nagłówek `X-Request-Id`; klient może przysłać
  `X-Request-Id` i `X-Conversation-Id` (trafiają do logów i Langfuse). Nowy scope klucza `logs` i endpointy
  `GET /v1/admin/logs[/stream]` (`admin.openapi.yaml` 0.2.0). Schematy `/v1/search`, `/v1/answer`, `/v1/chunks` bez zmian.

## 2.3.0 — 2026-12-22
baseline: 75ce94557970
- Zmiana semantyki bez zmiany schematu (RG-answer-attribution): odpowiedź `/v1/answer` z cytatami zaczyna się
  od odniesienia do dokumentu (np. „Na podstawie dokumentu „<tytuł>”, …”, „Zgodnie z regulaminem …”). To
  instrukcja w prompcie systemowym (`prompts/answer.md`), nie doklejanie w kodzie: brzmienie należy do modelu,
  tytuł jest brany dokładnie z kontekstu (`document_title_untrusted`), maks. 2 dokumenty, bez odniesienia przy
  `Nie wiem.` i pytaniu doprecyzowującym. Kontekst fragmentu niesie też `document_source_url`; gdy jest, tytuł
  w `text` jest linkiem markdown `[tytuł](source_url)`. Serwer zostawia w `text` wyłącznie linki do `source_url`
  przekazanych modelowi (pozostałe sprowadza do etykiety). Klienci renderujący `text` jako zwykły tekst zobaczą
  surowy zapis linku. Strumień `token` jest surowy, ramka `answer` niesie tekst po filtrze linków.

## 2.2.0 — 2026-12-22
baseline: 75ce94557970
- Zgodne wstecz (RG-manifest-titles): `results[].source_url` w `/v1/search` i `sources[].source_url` w `/v1/answer`
  (link do oryginału na stronie banku z manifestu korpusu; `null`, gdy nieznany). `title` niesie teraz tytuł z
  manifestu (tekst linku na stronie banku), gdy dokument jest w manifeście; w przeciwnym razie tytuł z metadanych
  pliku lub nazwy pliku. Tytuł nie jest już zgadywany z treści dokumentu.

## 2.1.0 — 2026-12-21
baseline: cb1b60845b12
- Zgodne wstecz (RG-doc-dates-titles): lista i szczegóły dokumentu zwracają
  addytywnie top-level `title`, `created_at` i `updated_at`; `Document` zawiera
  także `updated_at`. Tytuł pochodzi z metadanych PDF/DOCX albo z nazwy pliku
  bez rozszerzenia. Pole `title` wyników `/v1/search` pozostaje wymagane i niesie
  ten czytelny tytuł zamiast technicznego sluga/stemu.

## 2.0.0 — 2026-12-21
baseline: cb1b60845b12
- **ŁAMIĄCE** (RG-drop-drex-fields, etap B, D-136; skoordynowane wydanie z SimplyBotem, który czyta już
  `gemini_decisions` — PR SimplyBot #263; zamiast osobnej ścieżki `/v2` ścieżki pozostają `/v1/*`, wersja
  dokumentu kontraktu skacze do 2.0.0). Usunięte z odpowiedzi, wycofane w 1.4.0: `drex_rejected`
  (zamiennik `gemini_decisions_rejected`), `stages.drex` (`stages.gemini_decisions`), `timings_ms.drex`
  (`timings_ms.gemini_decisions`; dotyczy też `timings_ms` w `/v1/answer`), `trace.drex` i `trace.drex_skipped`
  (`trace.gemini_decisions[_skipped]`), wartość `degraded: drex_skipped` (`gemini_decisions_skipped`, dla każdego
  decidera). Skrócono okres deprecjacji z 90 dni (reguła 3 `versioning.md`) na jawne polecenie właściciela.
- Bez zmian: żądanie (`pipeline.stages.drex`, `decider: drex_max`) oraz zdarzenie SSE `stage: drex`
  emitowane przy `decider: drex_max`. Migawka SSE (`sse-snapshot.json`) odświeżona (klucz `drex_rejected` →
  `gemini_decisions_rejected`).

## 1.6.0 — 2026-12-21
baseline: e7abba6f5361
- Zgodne wstecz (RG-groups-service-api, D-135): nowy scope klucza `groups` (nadawany jawnie w admin keys)
  i operacje zarządzania grupami aplikacji: `GET /v1/groups`, `POST /v1/groups` (tworzy grupę i przypina ją
  do klucza; limit 100 grup na klucz), `DELETE /v1/groups/{group_id}` (tylko grupy przypięte do klucza;
  kaskadowo trwale usuwa dokumenty i chunki). Admin: `DELETE /v1/admin/groups/{group_id}`. Migawka
  `/v1/search`/`/v1/answer` bez zmian.

## 1.5.0 — 2026-12-21
baseline: e7abba6f5361
- Zgodne wstecz wg polecenia właściciela (RG-docx-ingest, D-134): `POST /v1/documents` i `PUT /v1/documents/{id}`
  przyjmują także `.docx` (MIME `application/vnd.openxmlformats-officedocument.wordprocessingml.document`,
  ZIP z `word/document.xml`); nowy kod `invalid_docx` (odrzucone pliki, `error_code` joba) dla makr, plików
  zaszyfrowanych, zip-bomb i uszkodzonych. Chunki z DOCX mają `page: null` i `page_end: null` (lokalizator to
  `section`): `page` w `Fragment` (`/v1/search`), `/v1/chunks/{id}` i `Chunk` jest teraz `integer | null`.
  **Uwaga:** formalnie to zmiana typu pola odpowiedzi (reguła 2 `versioning.md`); klient SimplyBot nie czyta
  `page` (`consumers/simplybot.json`), ale klienci typowani jako `int` muszą obsłużyć `null`.

## 1.4.0 — 2026-12-21
baseline: e8970532a02f
- Zgodne wstecz (RG-rename-drex-fields, D-133): nowe nazwy pól etapu decyzji zamiast `drex*`:
  `gemini_decisions_rejected` (obok `drex_rejected`), `stages.gemini_decisions` (obok `stages.drex`),
  `timings_ms.gemini_decisions` (teraz zawsze, nie tylko dla Gemini), `trace.gemini_decisions[_skipped]` i
  `degraded: gemini_decisions_skipped` wypełniane przy każdym deciderze (także `drex_max`). Wartości nowych
  pól są identyczne ze starymi.
- **DEPRECATED, usunięcie w następnej wersji kontraktu (2.0.0):** `drex_rejected`, `stages.drex`,
  `timings_ms.drex`, `trace.drex`, `trace.drex_skipped`, `degraded: drex_skipped`. Usunięcie dopiero po sygnale
  właściciela, gdy SimplyBot przejdzie na nowe nazwy (etap B). Żądanie (`pipeline.stages.drex`,
  `decider: drex_max`) bez zmian.

## 1.3.0 — 2026-12-21
baseline: da914f89cac4
- Zgodne wstecz (RG-drop-drex, D-132): domyślny `pipeline.decider` to `gemini_decisions`
  (`google/gemini-decision-1`) zamiast `drex_max`; mediana etapu decyzji 964 → 311 ms. Enum bez zmian,
  `drex_max` nadal wybieralny. `timings_ms.drex` jest zawsze obecny (czas etapu decyzji, także dla Gemini;
  `timings_ms.gemini_decisions` bez zmian), `drex_rejected` i `stages.drex` bez zmian. Gdy etap decyzji
  zawodzi, `degraded` zawiera `gemini_decisions_skipped` (wartość już była w enum), nie `drex_skipped`.
  Klasyfikator zapytań (`query_class`) używa Gemini Decisions zamiast Drex Max.

## 1.2.0 — 2026-12-20
baseline: f9c791f284d0
- Zgodne wstecz: osobny `POST /mcp` udostępnia narzędzia `search` i `answer`
  z istniejącym Bearer read-scope i ACL; kontrakt odpowiedzi `/v1` pozostaje bez zmian.

## 1.1.0 — 2026-12-20
baseline: f9c791f284d0
- Zgodne wstecz: `scope.metadata` pozwala zawęzić wyszukiwanie do dozwolonych metadanych
  dokumentu; filtr nie rozszerza uprawnień ACL.

## 1.0.2 — 2026-12-20
baseline: 9a68952d0a00
- Zgodne wstecz (RG-CITATION-SCHEMA): `Fragment.content_hash` oraz w źródłach `answer` pola `page_end`, `section`,
  `content_hash` — tylko dodane pola odpowiedzi. Katalog błędów (RG-ERROR-CONTRACT) nie zmienia kodów już
  zwracanych klientom; dodaje `trace_id`/`Retry-After` do błędów autoryzacji.

## 1.0.1 — 2026-12-19
baseline: 83391f516b6b
- Zgodne wstecz: migawka kontraktu uwzględnia pole `title` (wcześniej było pomijane jako adnotacja,
  więc jego usunięcie nie byłoby wykryte). Kontrakt dla klientów bez zmian.

## 1.0.0 — 2026-12-19
- Zamrożenie `/v1`: `POST /v1/search`, `POST /v1/answer`, `GET /v1/chunks/{chunk_id}` (RG-contract-v1).
