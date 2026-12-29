# Ragger — strategia testów

**Status: POTWIERDZONA przez właściciela 2026-11-29** (Q-50 → D-116), z poprawkami
wpisanymi poniżej. Pełny przegląd ryzyk serwisu (cudze dokumenty, injection w PDF) to
SH-10 — dokument zaczyna od ryzyk znanych z decyzji i od pakietu `bench/`.

Skala (AGENTS.md): wpływ wysoki = utrata dostępu, danych lub pieniędzy albo awaria
publiczna; średni = funkcja działa gorzej, jest obejście; niski = kosmetyka.
Prawdopodobieństwo wysokie = obszar zmienia się co tydzień albo już zawiódł.

## 1. Kluczowe ryzyka

| Scenariusz | Wpływ | Prawdop. | Głębokość | Źródło |
|---|---|---|---|---|
| Użytkownik widzi fragmenty dokumentów innego użytkownika lub grupy (filtr ACL w Qdrant pominięty) | wysoki | średnie | **obowiązkowe od R0**: integracyjne na prawdziwym Qdrant, w tym próba z cudzym `owner_id`/`group_id` (abuse) | D-02, D-116 |
| Po ukończonym ingeście podgląd fragmentów dokumentu jest pusty, choć Qdrant ma chunki (katalog UI / `GET /v1/documents/{id}/chunks`) | średni | wysokie | integracyjne na prawdziwym Qdrant: lista chunków dokumentu zwraca zapisany tekst; dokument niewyszukiwalny → pusta lista | smoke RG-smoke-upload-qdrant-ui, `docs/r0-contracts.md` |
| Aplikacja z kluczem API pyta o grupy spoza przypisania | wysoki | średnie | **obowiązkowe od R3**: integracyjne API (abuse) — oczekiwane 403 + log bezpieczeństwa bez treści zapytania (D-115) | D-12, D-115, D-116 |
| Eskalacja uprawnień (abuse): zwykły użytkownik albo klucz bez grupy czyta cudzą grupę, albo odczyt admina (D-150) daje mu też zapis/usuwanie w cudzej grupie; odwrotnie — admin dostaje 403 w Laboratorium (ocena potwierdzona przez właściciela 2026-12-27) | wysoki | średnie | behawioralne API: admin → 200 w cudzej grupie i widzi dokument, user i klucz → 403 `forbidden_group`, admin upload/kasowanie bez członkostwa → odmowa — `test_session_acl.py`, `test_session_catalog_acl.py` | D-150, `docs/acl.md` |
| Admin dostaje w search/answer dokument z kosza albo niepublikowaną warstwę analizy, więc do odpowiedzi trafia wycofana lub niezatwierdzona treść (ocena potwierdzona przez właściciela 2026-12-26) | wysoki | średnie | integracyjne na prawdziwym Qdrant przez `/v1/search` i `/v1/answer`, sekret i konto admin: kosz i ukryta warstwa nie wracają ani nie trafiają do promptu, `scope.metadata` zawęża — `test_admin_visibility_qdrant.py` | D-61, D-148, D-150 |
| Klucz lub sesja spoza grupy kasuje, przywraca, purguje dokument albo czyta/anuluje jego job (trasy bez sprawdzenia ACL; wykryte w F2) | wysoki | średnie | behawioralne API (abuse): cudzy dokument i job → 404 `not_found`, własny działa; sprawdzone mutacją — `test_auth07_catalog_acl.py::test_foreign_writer_cannot_touch_document_or_its_jobs` | F2, `docs/acl.md` |
| Tura głosowa `/v1/answer` milczy dłużej niż budżet (provider LLM lub rewrite zawiesza strumień) — rozmówca słyszy ciszę i się rozłącza | średni | średnie | behawioralne: ramka `answer_timeout` w budżecie, anulowanie providera, rewrite po czasie, `text` bez limitu — `test_answer_voice.py` | F3, ADR 0001, `docs/api/voice-channel.md` |
| Klucz voicebota prosi w turze głosowej o cudzą grupę (abuse) | wysoki | średnie | behawioralne API: 403 `forbidden_group` przed LLM w `style=voice` — `test_answer_voice.py` | F3, `docs/acl.md` |
| Klient MCP omija Bearer albo przekazuje cudzą grupę/tożsamość w argumentach narzędzia | wysoki | średnie | behawioralne JSON-RPC: read-scope wymagany, obca grupa → błąd narzędzia bez wyników/sekretu; mutacja pomijająca `scope` musi czerwienić test | API-05, AUTH-07, D-131 |
| Sesja i klucz dostają różną odmowę/log dla tej samej cudzej grupy (search, answer, upload) | średni | średnie | behawioralne: 403 + jeden rekord `forbidden_group` dla obu rodzajów principala — `test_acl_rule.py` | F2, `docs/acl.md` |
| Nieaktualne cookie sesji blokuje dostęp mimo poprawnego Bearera albo powoduje powtarzające się 401 w UI | średni | wysokie | behawioralne API: stare cookie z Bearerem i bez; UI: skasowanie stanu i dokładnie jedno ponowienie | RG-stale-session-fix |
| Ważne cookie z `/v1/admin/login` jest uznane za nieaktualne albo dostaje filtr ACL użytkownika | wysoki | wysokie | behawioralne API: Search i Rozmowy zwracają 200 bez kasowania cookie; filtr Qdrant administratora bez ograniczenia właściciela i grup; zły sekret nadal kasowany | RG-stale-session-fix, `docs/acl.md` |
| Klucz (OpenRouter, Langfuse, Sentry, API) poza `.env`: w logach, eventach Sentry, odpowiedziach API albo raportach bench | wysoki | niskie | behawioralne na wychodzących logach, eventach i raportach z syntetycznym sekretem (QA-24) | AGENTS.md, D-116 |
| Klucz lub nagłówek auth trafia do Langfuse razem z treścią | wysoki | średnie | behawioralne na wychodzącym OTLP z syntetycznym kluczem w treści (`test_langfuse_search`, `test_answer_llm`) | D-138, AGENTS.md |
| „Analizuj i reindeksuj” publikuje wynik bez zgody człowieka albo bez zatwierdzonego planu — klienci dostają niezatwierdzoną treść finansową (ocena potwierdzona przez właściciela 2026-12-27) | wysoki | niskie | behawioralne API: publikacja przed akceptacją planu i z nierozstrzygniętymi flagami → 409, wyszukiwanie bez zmian — `test_analyze_reindex.py` | D-148 |
| Liczba, której nie ma w źródle (halucynacja opłaty/oprocentowania), trafia do indeksu nieoznaczona (ocena potwierdzona przez właściciela 2026-12-27) | wysoki | średnie | behawioralne: liczba spoza źródła → flaga `number_not_in_source` z wartością, edycja ręczna przelicza kontrolę, odrzucona pozycja przywraca oryginał — `test_analyze_reindex.py` | D-148, `docs/proposals/analizuj-i-indeksuj.md` |
| Rollback grupy/dokumentu nie wraca do wersji ze starego trybu albo sesja przekracza twardy limit kosztu (ocena potwierdzona przez właściciela 2026-12-27) | wysoki | niskie | behawioralne: publikacja → rollback przywraca widoczność wersji domyślnej na warstwie Qdrant; limit zatrzymuje job bez śladu w indeksie — `test_analyze_reindex.py` | D-148 |
| Klucz bez scope `analyze_reindex`, cudza grupa lub cudzy dokument uruchamia/odczytuje sesję (abuse; ocena potwierdzona przez właściciela 2026-12-27) | wysoki | średnie | behawioralne API: 403 / 404 bez ujawnienia, 401 bez klucza — `test_analyze_reindex.py`, `test_route_auth_audit.py` | D-148, `docs/acl.md` |
| Chwilowa awaria albo ucięta odpowiedź dostawcy LLM kończy sesję „Analizuj i reindeksuj” i opłacona praca przepada; właściciel nie widzi przyczyny (ocena potwierdzona przez właściciela 2026-12-29) | średni | wysoki | behawioralne: błąd przejściowy → ponowienie → sukces; ucięty JSON → powtórka z większym budżetem; błąd jednej partii/weryfikatora → sesja w `review` z ostrzeżeniem; błąd trwały → `failed` z przyczyną w komunikacie; restart → `review` — `test_analyze_reindex.py` | D-153, sesje z 26–28.12 |
| Publikacja analizy ukrywa treść, której nikt nie przeanalizował ani nie zatwierdził, więc bot przestaje na nią odpowiadać (ocena potwierdzona przez właściciela 2026-12-29) | wysoki | wysoki | behawioralne: nieudana partia → publikacja → jej fragment nadal widoczny, objęty pozycją zastąpiony, rollback przywraca całość; dokładne duplikaty objętego fragmentu ukryte — `test_analyze_reindex.py` | D-154, SimplyBot #339 |
| Sekret trafia do commita i publicznej historii repo (abuse; ocena potwierdzona przez właściciela 2026-12-27) | wysoki | średnie | behawioralne: staged klucz lub plik `.env` blokuje i nie jest wypisywany — `test_check_secrets.py`; job `gitleaks` w `secrets.yml`, bez `paths-ignore` | D-149, AGENTS.md |
| Zwykły klucz aplikacji czyta logi wszystkich aplikacji albo klucz pojawia się w logu | wysoki | średnie | integracyjne: 401/403, redakcja (`test_admin_logs`, `test_route_auth_audit`) | D-139, AGENTS.md |
| Langfuse niedostępny lub bez kluczy psuje Search/Answer | średni | średnie | test błędu i odrzuconych spanów; brak tracera = zero żądań | D-138 |
| Fragmenty podają różne opłaty/warunki, a model wybiera jeden wariant albo pokazuje kwoty z gołymi `[n]` bez źródeł — użytkownik dostaje błędną lub niepotwierdzoną kwotę | średni | średnie | kontrakt serwera: abstain z pytaniem zachowuje treść, `sources == []` — `test_answer_llm.py::test_conflicting_fragments_clarification_abstain_preserves_question`; zachowanie LLM (prompt `answer`) — ręczny smoke / bench, nie w CI | F4, #185 |
| Dopytanie zmieszane z odpowiedzią: model pyta „o jaką kartę?” i w tej samej turze wymienia stawki z `[n]`, a abstain nie ma źródeł — klient widzi kwoty bez pokrycia (G1 id 4, 6, 7, 10) | średni | wysokie | behawioralne: z dopytania zostaje samo pytanie bez kwot i `[n]`, pytanie z kwotami → „Nie wiem.” — `test_answer_llm.py::test_clarification_mixed_with_rates_keeps_only_the_question`; sprawdzone na kodzie sprzed zmiany (FAIL) | G2, `docs/eval/toipa-g1-findings-ragger.md` |
| Fragment z tabeli właściwego produktu nie nazywa go w treści — model fałszywie odmawia „Nie wiem.” (G1 id 1, 2) | średni | średnie | behawioralne: tytuł dokumentu trafia do kontekstu LLM jako `document_title_untrusted`; „Nie wiem.” z `abstain:false` to zwykła odmowa, nie `answer_invalid` — `test_answer_llm.py`; zachowanie modelu — ręczny przebieg macierzy G1 (findings, sekcja G2) | G2 |
| Model odpowiada, cytując wyłącznie słabe fragmenty (najlepszy fragment przeszedł bramkę) — użytkownik dostaje kwotę bez realnego pokrycia | średni | średnie | behawioralne API: cytat tylko słabego → „Nie wiem.” bez źródeł (też ze `stream_tokens`); cytat mocnego lub obu → odpowiedź zostaje; próg wyłączony → bez zmian — `test_answer_abstain_threshold.py` (`test_answer_citing_only_weak_evidence_is_nie_wiem`); sprawdzone mutacją | F4, API-08 |
| Odpowiedź bez pokrycia w dokumentach zamiast „nie wiem” | średni | wysokie | benchmark `must_abstain` + testy behawioralne bramki (R2) | D-80, quality-vision §4 |
| Golden case wskazuje cytat, którego nie ma na stronie | **wysoki** („nie może tak być”) | wysokie | behawioralne + brzegowe (walidator, generate, review, promote) | golden-set-v1 G1, D-116 |
| Duplikaty w golden secie | **wysoki** (eliminować od razu) | średnie | behawioralne: dedup w `generate` i `validate` | golden-set-v1 G3, D-116 |
| Normalizacja cytatu zbyt ostra lub zbyt luźna | średni | wysokie | istniejące testy behawioralne + przegląd właściciela | golden-set-v1 G2 |
| Niespójny case (`must_abstain` z dowodem, `multi_hop` z jednym dowodem) | średni | średnie | istniejące testy + przegląd właściciela | golden-set-v1 G5 |
| Rozkład kandydatów bez `abstain` | niski | średnie | test planu kwot + przegląd właściciela | golden-set-v1 G7 |
| Utrata stanu przeglądu kandydatów | wysoki | niskie | behawioralne (zapis atomowy, blokada, świeży odczyt) — bez zmian | golden-set-v1 G4 |
| Widok przeglądu dostępny spoza localhost (bind, Host, Origin) | wysoki | niskie | behawioralne | golden-set-v1 G6 |
| Niedozwolony `pipeline` (model spoza allowlisty, bm25+knn off) przepuszcza zapytanie | średni | średnie | kontrakt 422 — `test_pipeline_settings.py` | D-123, #234 |
| Bramka QA-17 zielona przy spadku hit@5/recall@5 poniżej 0,75 | wysoki | średnie | `quality_gate` na 20 ID uruchamiany lokalnie po zmianach w `bench/` (poza CI od D-149); progi zatwierdzone | QA-17, #232 |
| Przełącznik katalogu miesza dokumenty prywatne z grupowymi albo pusta lista nie mówi, że nic nie ma | średni | średnie | behawioralne UI: `GET /v1/documents?target=my\|group`, widoczne tytuły i pusty stan | RG-ui-catalog-target-filter, `docs/ingest-api.md` |
| Laboratorium pokazuje niezweryfikowaną różnicę (`reliable=false`) jako zwycięstwo konfiguracji — właściciel zmienia domyślne chunk/`top_k` na szumie | wysoki | średnie | behawioralne UI: porównanie z `reliable=false` jest oznaczone i nie ma etykiety „lepsze/gorsze” | RG-experiments-ui, `docs/eval/experiments-lab.md` §5 i §9 |
| Laboratorium wczytuje nieznany schemat albo uszkodzony JSON i rysuje wykresy z niepełnych danych | średni | średnie | behawioralne UI: `experiment-run.v2` i zły JSON → czytelny błąd, brak tabeli wyników | RG-experiments-ui, `docs/eval/experiments-lab.md` §7 |
| Ekran laboratorium startuje płatny przebieg bez zgody na pokazaną kwotę albo przy przekroczonym limicie (abuse kosztu) | wysoki | średnie | behawioralne UI: bez potwierdzenia kwoty brak CLI `--approve-cost-usd`; przy szacunku > limitu stan „przekroczony limit” i zablokowane potwierdzenie; UI nie woła runnera | RG-experiments-ui, `docs/eval/experiments-lab.md` §6 |
| Drill-down laboratorium pokazuje treść fragmentu bez `GET /v1/chunks/{id}` albo z pominięciem ACL klienta | wysoki | niskie | behawioralne UI: klik identyfikatora woła istniejące `getChunkContent`; błąd API zostaje komunikatem, bez treści z pliku wyniku | RG-experiments-ui, D-122, `docs/eval/experiments-lab.md` §6 |
| Streaming przepisania (pomiar pierwszego tokenu) psuje treść, więc użytkownik dostaje gorsze wyniki wyszukiwania (ocena potwierdzona przez właściciela 2026-12-27) | średni | średnie | behawioralne: treść ze strumienia = `standalone_query` — `test_ttft_metric.py::test_streamed_rewrite_keeps_its_text_and_measures_the_first_content_token` | D-151, #318 |
| Wolny strumień przekracza limit przepisania i wydłuża odpowiedź (ocena potwierdzona przez właściciela 2026-12-27) | średni | średnie | behawioralne: przerwanie po limicie — `test_ttft_metric.py::test_slow_stream_still_ends_at_the_rewrite_time_limit` | D-151, #318 |
| Podmetryka czasu do pierwszego tokenu zawyża sumę czasów (ocena potwierdzona przez właściciela 2026-12-27) | niski | średnie | behawioralne API: suma etapów = `total` — `test_ttft_metric.py::test_search_reports_rewrite_ttft_outside_the_stage_sum`; UI: `funnelTtft.test.ts` | D-151, #318 |

Odłożone do ścieżki **GUARDRAILS** (GR, poza R0; D-117): injection w treści PDF
(ING-06 → GR) i XSS w widoku przeglądu (GR-01). Obecne zabezpieczenia (treść PDF jako
dane w promptach, `textContent` zamiast HTML, test API) zostają; pełne testy abuse
powstaną w GR.

## 2. Dowody

Najmocniej mapę ukształtowały: rejestr decyzji (`docs/vision.md`), pipeline i
ewaluacja (`docs/quality-vision.md`), AGENTS.md (sekrety, Sentry, untrusted
content) i plan `.agent/context/changes/golden-set-v1/plan.md`. Brak historii
błędów — projekt startuje, więc prawdopodobieństwa są założeniami.

## 3. Obecny profil testów

- `bench/`: pytest, ruff, mypy strict; bramka **QA-17** lokalnie (D-149)
  (`ragger_bench.quality_gate --min-hit 0.75 --min-recall 0.75`, progi zatwierdzone
  2026-12-09); smoke offline fazy I; pełny golden QA-22 — właściciel.
- `backend/`: pytest (700+), ruff, mypy strict; marker `integration` +
  `QDRANT_TEST_URL` (loopback) dla Qdrant, w tym OPS-02 restore/alias.
- `frontend/`: vitest, eslint, prettier, `tsc`, `vite build`; panel ustawień lejka
  (pipeline D-123).
- CI (D-149): gitleaks, backend (+ Qdrant service) i frontend. Bench, testy Docling
  i build MkDocs są poza CI.
  Sieć poza loopbackiem zablokowana w testach (`conftest.block_network`).

## 4. Fazy QA

- Przegląd planu: mapa ryzyk zmiany w `plan.md`.
- TDD / implementacja: testy behawioralne dla ryzyk wysokich i średnio-wysokich.
- Implementation review: sprawdzenie głębokości testów względem mapy.
- CI: lint, typy, testy, walidator golden setu `--schema-only`.
- Przed wydaniem (lokalnie): `ragger bench` vs baseline (QA-08).

## 5. Przydatne typy testów

Jednostkowe (normalizacja, reguły schematu), integracyjne (pliki, HTTP lokalnie,
Qdrant w compose), kontraktowe API (`/search`, `/answer`, OpenAPI), abuse (ACL,
klucze API, injection), benchmark jakości jako test regresji. Nie warto:
testów wydajności obciążeniowej (jeden użytkownik lokalnie), e2e przeglądarkowych
dla widoku przeglądu golden setu (narzędzie wewnętrzne — wystarczy HTTP).

## 6. Wzmocnienia pracy agenta

Celowe psucie chronionej reguły (np. wyłączenie normalizacji `|`) i sprawdzenie,
że test czerwienieje; niezależny reviewer; generowanie wejść brzegowych i
abuse z mapy; testy asercji na wyniku, nie na mockach.

## 7. Cookbook

- Testy `bench/`: `bench/tests/test_<moduł>.py`, fikstury w `bench/tests/conftest.py`
  (`corpus` tworzy manifest i cache stron w `tmp_path`).
- Zewnętrzne usługi: OpenRouter zastępuje `FakeLLM` (obiekt z metodą
  `complete(messages) -> str`), wstrzykiwany do generatora; nigdy prawdziwa sieć.
- Jeden test: `cd bench && uv run pytest tests/test_validate.py -k quote`.
- Wzór do skopiowania: `bench/tests/test_validate.py`.

## 8. R0 — SH-13 kontrakty

Źródła: SH-13/ING-01/API-11/UI-12 w roadmapie, ADR 0001, D-115/D-116.
Oceny nie obniżają istniejącej głębokości testów. Kontrakty nie dowodzą działania
pipeline'u; przed odbiorem R0 obowiązują testy rzeczywistych integracji.

| Scenariusz | Wpływ | Prawdop. | Teraz / przy implementacji |
|---|---|---|---|
| Obce chunki/status joba ujawnione użytkownikowi (abuse) | wysoki | średnie | brak ACL odrzucony modelem / prawdziwy Qdrant + API AUTH-04 |
| Job completed mimo błędu indeksu | średni | średnie | fake error/retry i status model / worker ING-01 |
| Utrata relacji dokument-job | wysoki | niskie | SQLite FK i constraints / trwałość SH-11/ING-01 |
| UI nie kończy SSE lub myli pozycje retrieverów | średni | wysokie | schematy i przykłady / API-11 + UI-12 |
| Błędny PDF odrzuca dobrą resztę paczki | średni | średnie | rozłączne upload items / multipart ING-01 |
| Sekret lub zapytanie trafia do logu odmowy | wysoki | niskie | zamknięty SecurityLog / przechwycenie wyjść QA-24 |
| Zakładka Search Simply wysyła inne żądanie niż SimplyBot (top_k, próg, grupa) — właściciel wyciąga błędne wnioski o bocie | średni | średnie | behawioralne UI: dokładne ciało żądania, rerank pominięty, błąd jednej kolumny porównania | prośba właściciela 2026-12-26, D-145–D-147 |
| Zakładka Search Simply uruchamia płatne wyszukiwanie dla pustego lub błędnego formularza albo omija ACL grup (abuse) | wysoki | niskie | behawioralne UI: zablokowany przycisk bez wywołań, brak nagłówka autoryzacji; ACL: `test_simplybot_search.py` | prośba właściciela 2026-12-26, AUTH-07 |

## 9. IDX-01 / AUTH-04

Oceny i scenariusze: `.agent/context/changes/idx-01-auth-04/plan.md`.
ACL zachowuje wysoki wpływ/średnie prawdopodobieństwo D-116. Sprawdzamy obcy
owner/group/doc scope, brak principala, niepełny ACL i dozwolony współdzielony
punkt na rzeczywistych zapytaniach dense oraz sparse. Celowe wyłączenie ACL musi
powodować błąd testów. Weryfikacja schematu nie może kasować kolekcji z danymi.
Błędy providera/Qdrant i brak widoczności nie mogą kończyć indeksowania sukcesem.

## 10. IDX-02 / ING-04

Scenariusze i oceny: `.agent/context/changes/idx-02-ing-04/plan.md`.
Bezpieczne błędy embeddingów, batch/order/cache oraz adapter tekst→oba wektory
sprawdzamy na `httpx.MockTransport`. Autouse `backend/tests/conftest.py` blokuje
TCP/DNS; jedynym wyjątkiem są oznaczone testy Qdrant na wybranym porcie loopback.
Obecność OPENROUTER_API_KEY nigdy nie włącza sieci w pytest. spaCy testuje się
lokalnie na przypiętym modelu, słownik SQLite w tmp_path (restart i dwie instancje),
TF na niezależnych oczekiwanych wartościach bez IDF. Osobny, jawnie płatny smoke
nie jest częścią testów ani CI; usage/koszt zapisujemy w evidence zmiany.
