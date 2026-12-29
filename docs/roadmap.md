# Ragger — roadmap

Kanoniczne źródło planu (agent-toolkit `planning-boards`). Tablica
`docs/roadmap-kanban.html` jest widokiem pochodnym. Uruchamiasz ją przez
`python scripts/roadmap_server.py` → http://127.0.0.1:8765/ (komentarze,
decyzje).

Wizja i rejestr decyzji: `docs/vision.md`. Pipeline, ewaluacja i Langfuse:
`docs/quality-vision.md`. Otwarte pytania: `docs/open-questions.md`.

## MVP minimum (priorytet właściciela, 2026-11-30)

Źródło: `/Users/Filip/dev/mvp_minimum.md`. Jedyny cel: zielone „działa lokalnie”. Poza MVP na teraz: linki Langfuse, drafty bench #8/#11, głos, kosmetyka UI.
Status „Done” tylko po przejściu smoke na żywym stosie (raport cursora); sam kod na `main` nie wystarcza.

| # | Ścieżka | Status | Stan faktyczny (2026-11-30) |
|---|---|---|---|
| 1 | Ragger — dokumenty: upload PDF → ingest → chunki w Qdrant, widoczne w UI Dokumenty / search | **Done (smoke PASS)** | 2026-12-19: RG-smoke-upload-qdrant-ui na izolowanym compose (`ragger-cursor-f1`, porty 16333/18000/15173). Upload `ingest-ci.pdf` → SSE `parsing`→`chunking`→`indexing`→`completed` (`chunks_count=1`) → `GET /v1/documents/{id}/chunks` zwraca 1 fragment z `wartosc-1`; ten sam odczyt przez proxy UI `:15173`. Pierwszy przebieg: FAIL — job completed, lista chunków pusta (odczyt tylko z indeksu w pamięci). Poprawka: lista chunków z Qdrant. |
| 2 | Ragger — odpowiedź: pytanie w Answer → SSE z cytatami albo „nie wiem” (`/v1/answer`) | **Done (smoke PASS)** | 2026-11-30: PR #70 (`19fb8b0`) kopiuje `prompts/` do obrazu backendu (`/prompts`); po `build` + `up --force-recreate` `POST /v1/answer` zwraca `fragments` → `answer` → `done` bez `FileNotFoundError` (raport cursora); `/v1/answer` jest w OpenAPI żywego backendu. Wcześniej FAIL: stary obraz bez ścieżki, potem brak `prompts/` w obrazie |
| 3 | SimplyBot — zapytanie: tura w czacie → odpowiedź bota (klasyfikator + flow/wiedza) | Poza tym repo, niezweryfikowane | Do potwierdzenia raportem SimplyBota |
| 4 | SimplyBot → dokumenty z Raggera: `BOT_CORE_KNOWLEDGE_CLIENT=http` dostaje fragmenty z `/v1/search` (Źródła / cytaty), nie Fake | Poza tym repo, niezweryfikowane | Zależy od 1 (dokumenty w indeksie) i klucza API grupy; do potwierdzenia raportem SimplyBota |

Reguła aktualizacji: ścieżki 1–2 przechodzą na Done dopiero po smoke PASS (po restarcie backendu), nie wcześniej.

### Obszary pracy (priorytet właściciela)

Źródło: `/Users/Filip/dev/obszary_priorytet.md` (stan 2026-11-30). Agenci pracują tylko w wybranym obszarze.

| ID | Obszar | Status | Uwagi |
|---|---|---|---|
| A | Ragger → dokumenty (ścieżka 1) | **Done** | 2026-12-19: smoke PASS na izolowanym compose (upload, SSE, podgląd chunków); indeksacja kodem Done |
| B | Ragger → wyszukiwanie | Kod Done | Żywy search wymaga klucza API |
| **C** | **Ragger → odpowiedź (ścieżka 2)** | **Done** | PR #70 — `prompts/` w obrazie Dockera; smoke `/v1/answer` PASS |
| D | SimplyBot → rozmowa (ścieżka 3) | Częściowo | Poza tym repo |
| E | SimplyBot → dokumenty z Raggera (ścieżka 4) | Blocked | Bot musi wysłać `Authorization: Bearer`; zależy od D, A i B |
| F | Auth / klucze / ACL | Kod głównie Done | Test D-116 w CI zgłoszony jako flaky |
| G | Jakość / golden / bench | Właściciel / Blocked | Przegląd golden (`ragger-bench review`) i pełne runy bench/router-eval wykonuje właściciel (Filip); agenci tego nie prowadzą. PR #8/#11 zamknięte bez merge (poza kolejką) |
| H–J | Głos Track A, ewaluacja botów | Planned / częściowo | Po domknięciu tekstowego MVP |
| K | Docs / kosmetyka | Nie priorytet | Tylko przy sync po merge |

### Kolejka właściciela po MVP minimum (2026-11-30)

Kolejność wskazana przez właściciela; stan na 2026-11-30 po merge #106–#108. Wiersze w tabelach zadań poniżej są kanoniczne, a „Done” przy wycinkach znaczy zakres MVP thin opisany w wierszu zadania. Poza kolejką: EVAL SimplyBota.

| Blok | Zadania | Stan |
|---|---|---|
| Ingest | ING-08 (Done, #74; ostrzeżenia w UI #122), ING-11 (Done, #77; UI #118, #123), ING-10 (Done, #79; purge UI #124, test Qdrant #129), ING-06 (Done thin, #81; anty-wyciek LLM #125), ING-09 (Done #171 thin + wersje/dedup/UI; dedup w obrębie miejsca #194) | Done (ING-09 poza `external_id`, przywróceniem z kosza przez POST i panelem historii UI-08) |
| API | API-03 (Done, MVP thin: katalog #84, ślad #87, Idempotency-Key #127, UI #128), API-07 (Done, R0: #85, kosz → wyszukiwanie #129), API-04 (Done: Bearer #89/#90; audyt tras #131), API-06 (Done, wycinek: #91), API-09 (Done, wycinek: #94; rozmowy #100) | Done (wycinki) |
| Frontend | UI-02 Done #96 (+ nie-PDF #126, idempotency replay #130), UI-05 Done #112, UI-07 #98 (+ chunki w tabeli #130), UI-08 #101, UI-09 #103, UI-10 #105, UI-01 Done #140, UI-04 Done (MVP: użytkownicy i reset haseł) #150 | Done (wycinki); poza kolejką Planned: UI-11 |
| Router (RT) | RT-01…03 Done (#106–#109); RT-04 Done (#191, `4dd226f`); RT-07 pomysł P2 | RT-04: pipeline per część, sekcje, lokalne cytaty/abstencja i SSE — zaimplementowane; pomiar live pozostaje właścicielowi |

### Faza I (2026-12-07…09) — latencja, QA-15, bramka golden — **Done na `main`**

Scalone: #231 (warm-up/keepalive + QA-15 receptura Langfuse), #232 (QA-17 bramka
offline + QA-19 raport dowodów), #229 (zwijane Search/Answer). Budżet 2 s **miękki**.
Progi QA-17 hit@5 ≥ 0,75 i recall@5 ≥ 0,75 — **zatwierdzone** przez właściciela
2026-12-09. Ontologia CORE-17 / MCP (API-05) — poza zakresem.

### Faza J (2026-12-09) — lejek porównywalny, eksperymenty, alias — **częściowo Done**

Scalone: #233 (AG-01 + D-127 „poza EOG”), #234 (ustawienia lejka / Gemini decisions,
D-123, IDX-09), #235 (AG-02/AG-03 opt-in w `pipeline.agent`, D-126), #236 (QA-10 +
OPS-02 alias), #237 (czyszczenie nieaktualnych wzmianek w docs). Zostaje: pomiar
AG-02/03 i live sync Langfuse / restore na korpusie właściciela.

Następne (stan 2026-12-09): **priorytet — SimplyBot + QA-22 właściciela.** Upload per
user/grupa Done (F1 #193–#195). **Dalej:** klucz `write` dla SimplyBota; **AUTH-07**
tylko MCP (API-05); ING-09 reszta R5 (`external_id`, historia UI-08); kalibracja progów
abstencji/głosu; **nie** pełny reindeks PKOBP.

Ekran Laboratorium (`RG-experiments-ui`) czyta `experiment-run.v1` i nie startuje
płatnego przebiegu; UI-06 (werdykt benchmarku) zostaje Planned.

### TOiPA G1–G3 Done · start H (2026-12-02)

**G1–G3 Done.** Raport: SimplyBot `docs/eval/toipa-g1-g2-report.html` + lokalny
[eval/toipa-g1-g2-report.html](eval/toipa-g1-g2-report.html). **Koniec pracy na dziś
(2026-12-02).** Od następnej sesji — fazy **H0–H4** (wspólnie z SimplyBotem). Na start
kolejki: **aktualizacja Archify** (`docs/architecture/*`) oraz **dokumentacji** do stanu
po F1–F5 i G1–G3. Ontologia / pełny reindeks PKOBP poza H.

| Faza | Wymagania | Zakres Ragger | Done gdy |
|---|---|---|---|
| **H0** | Sync Archify + dokumentacja | Diagramy Archify; docs (roadmap, ACL/API/voice, eval) | Diagramy/docs zgodne z `main` po G3; walidacja Archify pass |
| **H1** | W1 trafność; W3 paritet z bot-core | Wsparcie #213 (tytuł dokumentu w kontekście); regresja id z macierzy TOiPA przy zmianach answer/search | SimplyBot H1 nie pada na lukę Raggera; clarify bez kwot trzyma |
| **H2** | W6/W7 (głównie SB; tu kontrakt stream) | Utrzymać kontrakt: final `answer` rozstrzyga vs `stream_tokens` (F4-REV-02) | Smoke Answer UI bez mylącego podglądu kwot |
| **H3** | W4 retrieval „poza EOG” | Id 3: 0 fragmentów → rewrite query i/lub decyzja indeksu (**bez** cichego full reindeksu PKOBP) | **Done** (#233): D-127 bez reindeksu; AG-01 rewrite po 0 trafieniach; smoke id 3 |
| **H4** | W5 polityka; W8 pomiar N× | Udział w aktualizacji scenariuszy/macierzy; N przebiegów `/v1/answer` | Macierz Ragger 1–10 po N runach; kryteria zaliczenia domknięte z właścicielem |

#### Done vs zostaje (sync F5, 2026-12-01)

| Obszar | Done na `main` | Zostaje |
|---|---|---|
| Upload per user / grupa (F1) | `POST /v1/documents` z `target=owner\|group:<id>`/`group_id`, 403 `target_forbidden`, dedup nazwa/hash w obrębie miejsca (#194); UI wyboru miejsca i kolumna „Miejsce” (#193; prywatny upload sesji opisany jako „Mój katalog” — poprawka F5); filtr `GET /v1/documents?target=my\|group` (#195); przełącznik UI „Wszystkie / Mój katalog / Dokumenty grup” z `target=my\|group` (RG-ui-catalog-target-filter); smoke uploadu PASS 2026-12-19 (izolowany compose, RG-smoke-upload-qdrant-ui) | klucz `write` dla SimplyBota (seed wydaje `read`) |
| ACL (F2) | Jedna reguła sesja vs klucz (`docs/acl.md`, `ragger/auth/acl.py`), ACL na `DELETE`/purge/restore i `/v1/jobs/{id}` (#197); kontekst ACL w Search i Answer (#196) | MCP (API-05) i test izolacji przez MCP (AUTH-07) |
| Głos (F3) | `style: "voice"`, budżet `ANSWER_VOICE_BUDGET_S`, `degraded: answer_timeout`, `docs/api/voice-channel.md` (#200); odczyt Web Speech + lokalizatory cytatów w Answer (#198, #199) | Kalibracja budżetu na żywym providerze (właściciel); UI-11 (ElevenLabs) Planned, poza Raggerem w tej fali |
| Abstencja (F4) | Prompt: sprzeczne fragmenty → pytanie doprecyzowujące; „Nie wiem.” gdy wszystkie cytowane fragmenty poniżej `ANSWER_MIN_RERANK_SCORE` (#202); czytelne „Nie wiem” vs „Dopytanie” w UI (#201) | Kalibracja progu na `must_abstain` (właściciel); ręczna aktualizacja nadpisań promptu w DB/Langfuse; zachowanie LLM wobec promptu niezmierzone (bench płatny) |
| Poza kolejką | — | QA-04/QA-22 (właściciel), ING-07, GR-01, R7; OPS-01 (Sentry): dziś opt-in (#258), do włączenia przez właściciela — brak DSN to luka gotowości produkcyjnej |

**Cel:** samodzielny serwis RAG, który po prostu działa. Użytkownik wrzuca PDF-y
i pyta, a Ragger zwraca właściwe fragmenty z cytatami i odpowiedź albo
„nie wiem”. Każdy etap jest mierzony na golden secie. Lokalna pokazówka, a
wszystkie modele idą przez OpenRouter.

**Pipeline na `main`:** AG-01 → BM25 (spaCy) ‖ kNN (`baai/bge-m3`) → RRF (k=60) → top 30
→ decider `noul` (Gemini Decisions, D-140; `none` w `pipeline`) →
Cohere `rerank-5-pro` → top 5 → `google/gemini-3.8-flash` z cytatami.
`POST /v1/simplybot/search` nie przepisuje pytania (D-145), zwraca do `top_k` trafień (D-146) i pomija rerank, gdy po decyderze jest mniej kandydatów niż `top_k` (D-147); `/v1/search` bez zmian.

Statusy: `Planned` · `Ready` · `In progress` · `Blocked` · `Done`. W kolumnie
zależności `MVP` / `P1` oznacza zakres (D-19).
Ścieżki: `SH` fundament · `AUTH` konta i dostęp · `ING` ingest · `IDX` wyszukiwanie ·
`API` API · `UI` frontend · `QA` jakość i ewaluacja · `RT` router (P1) ·
`AG` agentic (P1) · `OPS` utrzymanie.

## Fazy F1–F3 (decyzje właściciela 2026-12-19, stan 2026-12-29)

Opis kart (title/technical/business/depends_on): [`docs/roadmap-phases.json`](roadmap-phases.json), tablica
[`roadmap-phases.html`](roadmap-phases.html). Kontrakt współdzielony z SimplyBotem — zmiany wstecznie niezgodne tylko z nową
wersją (`docs/api/versioning.md`, historia w `docs/api/CHANGELOG.md`). Kolumna Stan: `Done` = scalone do `main` (numer PR),
`In review` = otwarty PR, `Draft` = szkic PR, `Planned` = bez PR.

| Faza | Karta | Priorytet | Stan | Zależności |
|---|---|---|---|---|
| F1 | RG-contract-v1 — Stałe zasady współpracy z Raggerem | P0 | Done (#242) | — |
| F1 | RG-contract-tests — Automatycznie pilnować zasad współpracy | P0 | Done (#248) | RG-contract-v1 |
| F1 | RG-write-key-records — Klient może bezpiecznie zapisywać dane | P0 | Done (#255) | RG-smoke-upload-qdrant-ui |
| F1 | RG-multi-client-isolation — Sprawdzić rozdział danych klientów | P0 | Done (#267) | RG-write-key-records |
| F1 | RG-smoke-upload-qdrant-ui — Ręcznie sprawdzić wgrywanie dokumentów | P0 | Done (#249) | — |
| F1 | RG-ERROR-CONTRACT — Jasne komunikaty o błędach | P0 | Done (#246) | RG-contract-v1 |
| F1 | RG-CITATION-SCHEMA — Stałe dane o źródle odpowiedzi | P0 | Done (#247) | RG-contract-v1 |
| F1 | RG-CLIENT-IDENTITY — Każda aplikacja ma własny dostęp | P0 | Done (#245) | RG-contract-v1 |
| F1 | RG-client-onboarding — Instrukcja podłączenia nowego klienta | P1 | Done (#263) | RG-contract-v1 |
| F1 | RG-admin-keys-ui — Admin zarządza dostępem w panelu | P1 | Planned | RG-write-key-records |
| F1 | RG-ui-catalog-target-filter — Osobno dokumenty prywatne i grupowe | P1 | Done (#252) | — |
| F1 | RG-mcp-server — Asystenci AI korzystają z Raggera | P2 | Done (#265) | RG-contract-v1, RG-multi-client-isolation |
| F2 | RG-bench-full-golden — Pierwszy pełny pomiar jakości | P0 | Planned (właściciel) | RG-qa10-langfuse-live |
| F2 | RG-METADATA-FILTERS — Zawężanie pytań do produktu | P0 | Done (#261) | RG-CITATION-SCHEMA, RG-CLIENT-IDENTITY |
| F2 | RG-QUERY-CONTEXT — Ragger rozumie pytania uzupełniające | P0 | Done (#251) | RG-contract-v1 |
| F2 | RG-variant-comparison — Wybierać ustawienia na podstawie liczb | P1 | Planned | RG-bench-full-golden |
| F2 | RG-agent-measure — Czy dokładniejsze szukanie się opłaca | P1 | Planned | RG-bench-full-golden |
| F2 | RG-abstain-calibration — Rzadziej zmyślać, rzadziej odmawiać | P1 | Planned | RG-bench-full-golden |
| F2 | RG-chunk-page-provenance — Cytat wskazuje właściwą stronę | P1 | Done (#256) | — |
| F2 | RG-qa10-langfuse-live — Wyniki pomiarów porównywane automatycznie | P1 | Done (#244) | — |
| F2 | RG-EVIDENCE-RANKING — Wyżej fragmenty z potrzebną wartością | P1 | Done (#264) | RG-METADATA-FILTERS |
| F2 | RG-eval-ragas-judges — Automatyczna ocena jakości odpowiedzi | P2 | Planned | RG-bench-full-golden |
| F2 | RG-chunk-profiles — Wybrać najlepszy sposób dzielenia dokumentów | P2 | Planned | RG-bench-full-golden, RG-experiments-runner |
| F2 | RG-golden-v2-banks — Dodać drugi bank do wiedzy | P2 | Planned | RG-bench-full-golden |
| F2 | RG-benchmark-verdict-ui — Ekran z wynikami pomiarów | P2 | Planned | RG-bench-full-golden, RG-experiments-ui |
| F2 | RG-qa12-promptfoo-contract — Automatyczna kontrola cytatów i faktów | P2 | Planned | RG-qa10-langfuse-live |
| F2 | RG-langfuse-span-gaps — Pełny ślad każdego zapytania | P2 | Done (#257) | — |
| F2 | RG-experiments-lab-design — Zaplanuj laboratorium eksperymentów | P1 | Done (#250) | — |
| F2 | RG-experiments-runner — Uruchamiaj eksperymenty na ustawieniach | P1 | Done (#262) | RG-experiments-lab-design |
| F2 | RG-experiments-ui — Ekran wyników eksperymentów z wykresami | P1 | Done (#268) | RG-experiments-runner |
| F3 | RG-rate-limits-quotas — Limity użycia dla każdego klienta | P0 | Done (#260) | RG-CLIENT-IDENTITY, RG-ERROR-CONTRACT, RG-contract-v1 |
| F3 | RG-sentry-monitoring — Natychmiast widzieć awarie | P1 | Done (#258; opt-in, DSN u właściciela) | — |
| F3 | RG-xss-csp — Zabezpieczyć widoki przed złośliwym dokumentem | P1 | Done (#254) | — |
| F3 | RG-CONTRACT-GOVERNANCE — Pilnować zgodności wersji z klientami | P1 | Done (#259) | RG-contract-v1, SB-ragger-client-isolation |
| F3 | RG-drop-drex — Szybszy decider: Gemini Decisions zamiast Drex Max (D-132) | P1 | Done (#271) | RG-CONTRACT-GOVERNANCE |
| F3 | RG-rename-drex-fields — Pola etapu decyzji bez nazwy dostawcy (D-133) | P1 | Done (#273) | RG-drop-drex |
| F3 | RG-docx-ingest — Wgrywanie dokumentów Word obok PDF (D-134) | P1 | Done (#275) | RG-contract-v1 |
| F3 | RG-groups-service-api — Aplikacja zarządza własnymi grupami (scope `groups`, D-135) | P1 | Done (#274) | RG-CLIENT-IDENTITY |
| F3 | RG-drop-drex-fields — Usunięcie pól `drex*` z `/v1` (kontrakt 2.0.0, D-136) | P1 | Done (#276) | RG-rename-drex-fields |
| F3 | RG-env-key-scopes — Zakres klucza z `.env` (`RAGGER_API_KEY_SCOPES`) | P2 | Done (#277) | RG-groups-service-api |
| F3 | RG-doc-dates-titles — Daty i czytelny tytuł dokumentu (kontrakt 2.1.0) | P2 | Done (#278) | RG-drop-drex-fields |
| F3 | RG-admin-log-stream — Konsola logów dla operatora (kontrakt 2.2.0, D-139) | P1 | Done (#286) | RG-qa10-langfuse-live |
| F3 | RG-remove-drex — Drex Max usunięty, zostaje Gemini Decisions (kontrakt 3.0.0, D-140) | P1 | Done (#287) | RG-drop-drex-fields |
| F3 | RG-flaky-tests-cleanup — Naprawić losowo padające testy | P2 | Done (#253) | — |
| F3 | RG-decision-threshold-setting — Próg Gemini Decisions jako ustawienie lejka | P1 | Done (#288) | RG-remove-drex |
| F3 | RG-doc-requires-group — Dokument ma co najmniej jedną grupę (D-142) | P1 | Done (#291) | — |
| F3 | RG-chunk-clean — Czyszczenie fragmentów przed indeksem (D-143) | P1 | Done (#292) | — |
| F3 | RG-ocr-fallback — OCR uszkodzonej warstwy tekstu PDF, `--doc-id`, `--force-ocr` (D-144) | P2 | Done (#294, #295) | — |
| F3 | RG-simplybot-search — `POST /v1/simplybot/search` bez drugiego przepisywania pytania (D-145), `top_k` trafień (D-146), pominięcie rerankingu przy mniejszej liczbie kandydatów (D-147) | P0 | Done (#296, #299, #300) | RG-remove-drex |
| F3 | RG-embedding-span — Span `embedding` w Langfuse | P2 | Done (#297) | — |
| F3 | RG-analyze-reindex — „Analizuj i reindeksuj”: sesja dialogowa z przeglądem człowieka, zawsze włączona (D-148); generator Gemini i weryfikator Haiku (D-152); odporność na błędy LLM (D-153); publikacja bez ukrywania fragmentów bez pozycji (D-154) | P1 | Done (#304–#308, #322–#324) | RG-simplybot-search |
| F3 | RG-search-simply-ui — Zakładka Search Simply w Laboratorium | P2 | Done (#309) | RG-simplybot-search |
| F3 | RG-ci-slim — Odchudzone CI i sprawdzanie sekretów przed commitem (D-149) | P2 | Done (#311) | — |
| F3 | RG-admin-role-read — Konto z rolą admin czyta wszystkie grupy (D-150) i nie widzi kosza ani ukrytych warstw (#315) | P1 | Done (#313, #315) | — |
| F3 | RG-ttft-metric — Czas do pierwszego tokenu jako podmetryka (D-151) | P2 | Done (#318) | — |

Odrzucone (Won't do, decyzja właściciela): RG-acl-integration-flaky; RG-slo-alerts; RG-state-postgres; RG-restore-runbook; RG-docker-image-slim; RG-ci-docker-build-gate — lista z uzasadnieniem w `roadmap-phases.json`.

## Kamienie milowe

Zasada MVP (koordynator, 2026-11-29): cienkie pionowe przyrosty — każdy uruchamialny end-to-end i prowadzący do wersji docelowej, bez prac poziomych na zapas. Zastępują dawne R-M0…R-M6; ID zadań bez zmian.

| ID | Kamień milowy | Status | Zależności |
|---|---|---|---|
| R0 | Walking skeleton: upload PDF → Docling → chunki → Qdrant → `/v1/search` (BM25 ‖ kNN → RRF) → fragmenty w UI; `ragger-bench` mierzy hit@k/recall na golden v1 | Blocked | — · 2026-11-30: wąska ścieżka upload → Docling → chunki → Qdrant → `/v1/search` (BM25 ‖ kNN → RRF) → UI jest na `main`; nie Done, bo brak pełnego `ragger-bench run` na golden v1 (QA-22, uruchamia właściciel) i przeglądu golden-v1 (QA-04, właściciel) · **blokada: weryfikacja właściciela** (przegląd golden QA-04, pełny bench QA-22), nie praca agentów |
| R1 | Rerank: Drex Max + Cohere z fallbackami; ślad dowodu per etap (lejek) i werdykt vs baseline w bench | Done | R0 · 2026-11-30: IDX-05…08 i QA-06…08 na `main` w zakresie smoke 1pct; PR #8/#11 (pełny lejek i werdykt) zamknięte bez merge — poza kolejką; pełny bench i werdykt na golden v1 robi właściciel |
| R2 | Odpowiedź LLM z cytatami albo „nie wiem” + Langfuse (Sentry jako opt-in: RG-sentry-monitoring #258, OPS-01) | In progress | R1 |
| R3 | Kontrakt `/v1/search` dla SimplyBota: stabilne OpenAPI + SSE + klucz API przypisany do grupy (SimplyBot S4 zależy od R3) | Done | R1 · 2026-11-30: API-11, API-01, AUTH-01, AUTH-06 na `main`; users/memberships → R4 |
| R4 | Konta i grupy: logowanie, admin, grupy i członkostwo w UI | In progress | R3 · 2026-12-01: AUTH-02 (#141), UI-01 (#140), AUTH-03 (#146), UI-04 (#150), AUTH-05 Done (#154 API, #157 UI, #161 ACL sesji search/answer, #170 ingest/katalog/upload) — konta, logowanie, zmiana własnego hasła, admin zakłada użytkowników, resetuje hasła i przypisuje członków do grup (API + UI), członek indeksuje w swoich grupach; AUTH-07 Done thin (#159: izolacja kluczy w search/answer). **Zostaje z AUTH-07 tylko MCP** (API-05 Planned); ACL katalogu `GET /v1/documents` i `/v1/answer` na prawdziwym Qdrant domknięte (#189, `de57a9e`) |
| R5 | Dokumenty jako produkt: API indeksowania, katalog, wersje, kosz, ślad ingestu, profile chunkowania | In progress | R4 · 2026-12-01: API-03, API-06, API-07, ING-08…11, UI-02, UI-07, UI-08, UI-10 Done; OPS-02 CLI/alias na `main` (#236); zostają ING-07, `external_id`, historia UI-08 |
| R6 | Czat, router, agentic, MCP, głos | Planned | R2, R4 · MCP: szkic PR #265 (RG-mcp-server) |
| R7 | Jakość pogłębiona i kolejne banki: RAGAS/DeepEval, Langfuse datasets, Promptfoo, bramka CI, porównania między bankami | Planned | R2 |
| R8 | GUARDRAILS (odłożone): injection w PDF, XSS w widokach z treścią dokumentów | Planned | R2 |

## Fazy dostawy (stan 2026-11-30)

Wąskie przyrosty R0/R3 scalone na `main`; pełny benchmark QA-22 wciąż robi właściciel ręcznie (agenci: tylko `golden-smoke-1pct`; pełny bench — `ragger-bench run` na całym golden v1 — uruchamia wyłącznie właściciel).

F17 (2026-11-30): scalone PR #57–#59 — IDX-07 Done (#59), QA-08 Done (#54, UI #58). R1 nadal In progress: otwarte PR #8 (lejek i metryki bench) i #11 (pełny werdykt).

F18 (2026-11-30): scalony PR #60 — API-10 Done (`parent_section`; pełny tekst sekcji w payloadzie to osobny follow-up).

F19 (2026-11-30): scalony PR #63 — QA-02 Done (loader promptów; podpięty `answer`).

Korekta stanu (2026-11-30): indeks i wyszukiwanie R0 (IDX-01…04, ING-04, API-11, AUTH-04) były w kodzie na `main` od PR #16, a roadmapa wciąż miała je jako Planned — poprawione na podstawie kodu i testów.

Korekta korekty (2026-11-30): w PR #66 statusy IDX-01…04, ING-04, API-11, AUTH-04 zostały błędnie zapisane jako Planned (błąd skryptu) — poprawione tutaj. Statusy Done z lokalnych zmian Hermesa przyjęte tam, gdzie potwierdza je kod (R1, R3, API-01, AUTH-01/06, UI-03, UI-12); R2, API-08, UI-05 zostają In progress (brak progu Cohere dla „nie wiem”; brak „dodaj do golden setu”). **Nieaktualne od F21** (#112–#115).

F21 (2026-11-30): scalone #112 UI-05 Done, #113 API-08 Done, #115 `npm run format`, #114 RT-04 In progress (dekomponer). Kolejka właściciela domknięta; następne małe: **UI-01**, **ING-09**; **QA-22** tylko właściciel.

F22 (2026-11-30, ~21:25): scalone #118/#123 (ING-11 UI), #119 (ING-09 `unchanged`), #122 (ING-08 ostrzeżenia), #124 (ING-10 purge UI), #125 (ING-06 anty-wyciek LLM), #126 (UI-02 komunikat), #127/#128 (API-03 Idempotency-Key), #129 (API-07 kosz → wyszukiwanie na Qdrant), #130 (UI-07/UI-02: kolumna chunków, 409 kosz, idempotency replay), #131 (API-04 audyt tras). RT-04 i ING-09 oznaczone Done **wyłącznie jako wycinki** (dekomponer; `unchanged`) — wpięcie RT-04 i wersjonowanie ING-09 nadal otwarte. Następne: UI-01/04, pełne RT-04, QA-22 (właściciel).

F23 (2026-11-30): **ewaluacja = właściciel.** Pełne runy golden/bench/router-eval i przegląd etykiet wykonuje Filip; agenci nie oznaczają ich jako In progress. QA-04 i QA-22 → Blocked (👤 Filip), obszar G → „Właściciel / Blocked”, R0 → Blocked z blokadą „weryfikacja właściciela”; pomiar routera na żywym Drex (RT-03) i przegląd `router-v1` po stronie właściciela. PR #8 i #11 (bench) zamknięte bez merge — poza kolejką. Agenci: tylko `golden-smoke-1pct`.

G4 (2026-12-01): sync po G1–G3 — scalone #141 (AUTH-02 Done) i #140 (UI-01 Done); R4 → In progress. Zostają AUTH-03, AUTH-05, UI-04 (panel admina), AUTH-07 (testy ACL sesji). Pełne RT-04, ING-09 (wersjonowanie) i QA-22 (właściciel) bez zmian.

H1 (2026-12-01): scalone #146 (AUTH-03 Done — API admina: użytkownicy i reset haseł) i #150 (UI-04 Done — panel w `AdminFeature`; MVP). R4 nadal In progress: zostają AUTH-05 (członkowie grup) i AUTH-07 (testy ACL sesji). Pełne RT-04, ING-09 (wersjonowanie) i QA-22 (właściciel) bez zmian.

H1b (2026-12-01): scalony #154 — AUTH-05 Done **jako wycinek** (API członkostwa użytkowników w grupach: `memberships`, `/v1/admin/groups/{id}/members`). R4 nadal In progress: UI członkostwa, użycie członkostwa w ACL sesji i uploadzie oraz AUTH-07 (testy ACL sesji). Pełne RT-04, ING-09 (wersjonowanie) i QA-22 (właściciel) bez zmian.

H1c (2026-12-01): scalone #157 (AUTH-05 UI — panel członków grup; AUTH-05 nadal wycinek: brak użycia członkostwa w ACL sesji/uploadzie) i #159 (AUTH-07 **Done thin**: izolacja grup dwóch kluczy API w `/v1/search` i `/v1/answer`; poza wycinkiem MCP, sesje/memberships, ACL katalogu `/v1/documents`, `/v1/answer` na prawdziwym Qdrant). R4 nadal In progress. Pełne RT-04, ING-09 (wersjonowanie) i QA-22 (właściciel) bez zmian.

H2 (2026-12-01): API-03 thin — przegląd `docs/ingest-api.md` vs kod; scalony #144 (filtry katalogu `status` i `q`). Status API-03 bez zmian (Done, MVP thin); poza przyrostem zostają `PUT /v1/documents/{doc_id}`, `target` (+ filtr), `external_id` przy uploadzie, historia wersji i widok grup/admina (R5, ING-09).

H3 (2026-12-01): fala D — **I** AUTH-05 UI członkostwa już na `main` (#157, `57a1899`; Vitest `AdminGroupMembersPanel`); **J** scalony #171 (`bdf7057`) — ING-09 **Done thin**: `PUT /v1/documents/{doc_id}` (stały `doc_id`, job wersji, podmiana chunków przed indeksem, `unchanged` przy tym samym hashu); **K** sync #172. R4 → In progress (AUTH-05: ACL sesji/upload; AUTH-07 poza wycinkiem). ING-09 poza wycinkiem: historia wersji, dedup po nazwie w `POST`, UI. Pełne RT-04 i QA-22 bez zmian.

H3b (2026-12-01): scalone #161 (ACL sesji w `/v1/search` i `/v1/answer`) i #170 (`fe9c550` — ACL sesji na ingest/katalog/upload, `group_ids` z członkostwa przy uploadzie); **AUTH-05 Done** (pełny zakres zadania R4). R4 nadal In progress — tylko reszta AUTH-07. ING-09, pełne RT-04 i QA-22 bez zmian.

H4 (2026-12-01): **ING-09** poza wycinkiem #171 — `GET /v1/documents` i `GET /v1/documents/{doc_id}` z `version` i `version_history`; dedup `POST` po nazwie (ta sama nazwa → ta sama `doc_id`, nowy job wersji); UI katalogu: kolumna wersji, akcja „Zastąp nową wersją” (`PUT`); testy `test_ingest_post_dedup.py`, Vitest katalogu i klienta PUT. Poza zakresem: `target`/`external_id`, przywrócenie z kosza przez POST, lista historii w UI-08.

F2 (2026-12-01): **jedna reguła ACL** — kanoniczny `docs/acl.md` + moduł `ragger/auth/acl.py` (sesja: katalog prywatny + grupy członkostw; klucz API: tylko grupy klucza). Ta sama odmowa dla sesji i klucza: cudza grupa → 403 (`forbidden_group` w search/answer, `target_forbidden` przy uploadzie) + jeden log `forbidden_group`; cudzy dokument → 404. Domknięta luka: `DELETE`/purge/restore dokumentu i `/v1/jobs/{id}` (status, SSE, cancel) nie sprawdzały ACL. Statusy zadań bez zmian (AUTH-07 nadal czeka na MCP).

F3 (2026-12-01): **tura głosowa `/v1/answer`** — `style: "voice"` (prompt `answer_voice`: 1–2 zdania, bez markdown; krótka odpowiedź OK), twardy budżet tury `ANSWER_VOICE_BUDGET_S` (domyślnie 6 s) → `degraded: answer_timeout` z anulowaniem providera, bez fan-outu RT-04. Cienki kontrakt kanału głosowego (grupa, cytaty, SSE): `docs/api/voice-channel.md`. Bez ElevenLabs w Raggerze; UI-11 bez zmian (Planned).

F4 (2026-12-01): **prompt `answer` — sprzeczne fragmenty → dopytanie** — gdy fragmenty dają wykluczające się odpowiedzi, a pytanie nie wskazuje wariantu, model zwraca `abstain: true` z jednym pytaniem doprecyzowującym (2–3 warianty), bez wybierania/uśredniania i bez „Nie wiem.”; gdy pytanie wskazuje wariant — odpowiada normalnie. Pytanie doprecyzowujące bez kwot i cytatów `[n]`, bo przy `abstain` serwer nie zwraca `sources` (#185). Pipeline: przy ustawionym `ANSWER_MIN_RERANK_SCORE` (API-08) odpowiedź, której **wszystkie cytowane** fragmenty są poniżej progu, zamienia się w „Nie wiem.” bez źródeł (bramka przed LLM sprawdza tylko najlepszy fragment) — ścieżka zwykła, głosowa i dekompozycja. Brak dowodów (0 fragmentów po Drex) już wcześniej dawał „Nie wiem.” bez LLM. Próg nadal bez domyślnej wartości — kalibracja na `must_abstain` u właściciela. Nadpisanie promptu w DB/Langfuse wymaga ręcznej aktualizacji; `answer_voice` bez zmian.

F5 (2026-12-01): **sync roadmapy po F1–F4** — scalone #193 (UI wyboru miejsca uploadu + kolumna „Miejsce”), #194 (API `target`), #195 (filtr katalogu `target=my|group`), #196 (kontekst ACL w Search/Answer), #197 (F2), #198/#199 (odczyt i lokalizatory cytatów pod Answer), #200 (F3), #201 (UI „Nie wiem” vs „Dopytanie”), #202 (F4). Statusy: UI-02 i UI-07 bez „wyboru miejsca / dokumentów grup” w pozostałościach, API-03 / API-07 / ING-09 z `target` Done, R5 → In progress. Poprawka przy okazji: prywatny upload sesji (`group_ids = [user:<id>]`) był w katalogu opisywany jako „Grupa: user:…” — teraz „Mój katalog”. Bez reindeksu korpusu PKOBP. Podsumowanie „Done vs zostaje” — sekcja wyżej.

F1 (2026-12-19): **RG-ui-catalog-target-filter** — przełącznik katalogu „Wszystkie / Mój katalog / Dokumenty grup” woła `GET /v1/documents?target=my|group`; test App sprawdza żądanie, rozdzielone tytuły i pusty stan „Brak dokumentów — wgraj PDF powyżej.”

| Faza | Zakres | Status | Dowód |
|---|---|---|---|
| A | `/v1/search` (JSON + SSE) + smoke 1 case golden | Done | PR #19, `docs/faza-a-smoke.md` |
| B | Admin UI: aplikacje → grupy, tworzenie grup i pierwszego klucza (frontend) | Done | PR #20 (UI) + PR #22 (backend `/v1/admin/*` zamontowany, kontrakt `docs/api/admin.openapi.yaml`) |
| C | Korpus + ACL: `ragger-admin seed simplybot`, `corpus grant`, smoke SimplyBota | Done | PR #18, `docs/development.md` |
| D | Logowanie admina: `ADMIN_LOGIN`/`ADMIN_PASSWORD` + session cookie (zastępuje `RAGGER_DEV_ADMIN_SESSION`); śledzenie: Langfuse Cloud. Sentry poza zakresem tej fazy (brak monitoringu = luka gotowości produkcyjnej) | Done | PR #23 (bootstrap `ADMIN_*` + `admin_session_secret`), PR #24 (sync faz) · PR #75 scalony (`cbc66d3`) — `ADMIN_LOGIN`/`ADMIN_PASSWORD` w `.env.example`, `POST /v1/admin/login` (cookie `ragger_session`) i `/v1/admin/logout` |

Uruchomienie seedu SimplyBota i Admin UI: `docs/development.md` → „Korpus i ACL SimplyBota” oraz „Admin UI”.

## Czeka na właściciela

Jedno miejsce na sprawy, których agent nie rozstrzyga. Decyzje z opcjami są też w
`docs/open-questions.md` (kolumna Decisions na tablicy).

| Sprawa | Gdzie | Co odblokowuje |
|---|---|---|
| Przegląd 150 kandydatów (roboczy golden-v1 = pierwsze 40, D-119; właściciel przejrzy całość później); cel 80–100 zaakceptowanych | `cd bench && uv run ragger-bench review` → http://127.0.0.1:8767 | zweryfikowany golden-v1 (QA-22 już odblokowane na roboczym secie) |
| Akceptacja diagramów | `docs/architecture/overview.html`, `query-pipeline.html`, `golden-set.html` (spis: `index.html`) | — |

Rozstrzygnięte 2026-11-29: ADR 0001 (Q-49), oceny ryzyk (Q-50), budżet `generate` (Q-48), budżet latencji (Q-47).

## Podział pracy (R0–R3)

Zatwierdzony przez właściciela 2026-11-29. Wykonawca jest przy każdym zadaniu jako `👤 claude|codex|cursor`.
Każdy pracuje na własnym branchu w worktree ukrytym w repo (`.worktrees/<agent>`, ignorowane przez git — decyzja właściciela: jeden folder projektu), w rozłącznych katalogach; review krzyżowe wg agent-toolkit
(codex → claude, claude → codex, codex → cursor). Claude prowadzi: kontrakty (SH-13), scalanie, E2E, bench, roadmapa.

| Agent | Obszar | Katalogi | Branch R0 / worktree |
|---|---|---|---|
| cursor | ingest (SH-11, ING-02…), współdzielony Docling | `backend/…/ingest`, `packages/ragger-docling`, `bench/` (extract) | `feat/r0-ingest` · `.worktrees/cursor` |
| claude | jakość/bench, kontrakty, dokumentacja, integracja | `bench/`, `docs/` | `feat/r0-ingest` (główny checkout `~/dev/Ragger`) · SH-13 |
| codex | indeks i wyszukiwanie: Qdrant, embeddingi, BM25/lematy, RRF, `/v1/search`, compose | `backend/…/index`, `backend/…/search`, `backend/…/api` | `feat/r0-search` · `.worktrees/codex` |
| cursor | UI: upload, status ingestu, chunki, wyniki z pozycjami; potem lejek, playground, 👍/👎 | `frontend/` | `feat/r0-ui` · `.worktrees/cursor` (start na mockach z OpenAPI) |

Kolejność R0: SH-13 (claude) → równolegle ścieżki claude / codex / cursor → scalenie, E2E na korpusie PKO, pierwszy `ragger-bench run` (claude).

## Zadania

### R0 — przyrost / R0

Gotowe, gdy: PDF wrzucony w UI jest przeszukiwalny, a `ragger-bench run` daje hit@k/recall per BM25/kNN/RRF na golden v1.

Zakres R0 (walking skeleton, bez prac na zapas): **upload PDF → Docling → chunki → Qdrant →
`/v1/search` (BM25 ‖ kNN → RRF) → lista fragmentów w UI + pomiar hit@k/recall na golden v1**.
Jeden lokalny właściciel (bez logowania), pole ACL w payloadzie od pierwszego dnia, bez
rerankingu, LLM, Langfuse i kluczy API (to R1–R3). Fundament (SH-01…SH-10) jest już w tym
przyroście, bo skeleton i golden set powstały przed podziałem na przyrosty.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| SH-01 | Repo + agent-toolkit `init/install/setup/check` (backend) | Done | 2026-11-28; `check: clean` |
| SH-02 | Zbudować indeks Graft (`npx -y @nanonets/graft build`) | Done | 2026-11-29: indeks Graft zbudowany przez koordynatora (`graft/` ignorowany przez git, `.ignore` przywraca go do wyszukiwania) |
| SH-03 | Wcześniejsze podejście do RAG właściciela | Done | 2026-11-28: brak, budujemy od nowa |
| SH-04 | `problem-framing` + ADR: stack, granice serwisu, budżet latencji, kontrakt API | Done | 2026-11-29: ADR 0001 i kontrakt `/v1/search` zaakceptowane (Q-49 → D-112…D-115) |
| SH-05 | Szkielet monorepo: `backend/` (uv, Python 3.12, FastAPI, src layout, ruff/mypy/pytest) + `frontend/` (React + Vite + Tailwind) | Done | 2026-11-29: ragger-codex, `feat/skeleton` 8219623 (FastAPI `/health`, React/Vite/Tailwind); scalone do `feat/golden-set-v1` |
| SH-06 | CI: Gitleaks + lint/format/type/test dla backendu i frontendu oraz bench | Done | 2026-11-29: zielone CI na PR #1; PR #1 scalony do `main` (potwierdzenie właściciela); 2026-12-26: zakres CI zawężony (D-149) |
| SH-07 | `docker-compose`: Qdrant (przypięta wersja, wolumen, dashboard tylko na localhost:6333) + backend + frontend | Done | 2026-11-29: ragger-codex; Qdrant v1.16.3, wolumen, porty na 127.0.0.1; `docker compose up` jeszcze niesprawdzony |
| SH-08 | `.env.example`: `OPENROUTER_API_KEY`, `LANGFUSE_*`, `SENTRY_DSN`; bez sekretów w repo | Done | 2026-11-29: unia zmiennych obu gałęzi (OPENROUTER, LANGFUSE_*, SENTRY_DSN, QDRANT_URL, BACKEND_URL) |
| SH-09 | Diagram Archify `docs/architecture/overview.*` | Done | 2026-11-28; aktualizowany po decyzjach |
| SH-10 | `docs/testing-strategy.md` (`test-strategy`): ryzyka, abuse case (cudze dokumenty, injection w PDF) | Done | 2026-11-29: mapa ryzyk potwierdzona przez właściciela (Q-50 → D-116); GUARDRAILS odłożone (D-117) |
| SH-11 | Compose: trwały wolumen `ragger_data` dla PDF-ów i SQLite backendu (rozbieżność ADR #2) | Done | 👤 cursor · 2026-11-29: `ragger_data` → `/data`, root `.dockerignore`, Dockerfile/HF_HOME; `docker build` OrbStack **3.76GB** (REV-03) |
| SH-13 | Krok 0 R0 — kontrakty przed pracą równoległą: schemat chunka i metadanych, kolekcja Qdrant (named vectors, payload, ACL), SQLite (`documents`, `ingest_jobs`), granica `index_chunks(chunks)`, OpenAPI endpointów ingestu (upload, status joba SSE, lista chunków) i `/v1/search` (zdarzenia SSE `stage`/`result`, `stages.bm25/knn/rrf`, 403 + log bezpieczeństwa); ryzyka R0 w `testing-strategy.md` | Done | 👤 codex · R0 · SH-04; 2026-11-29: kontrakty b1e17bc, 20 testów, niezależny review approve, CI 46236245671 success; `.agent/context/changes/sh-13-r0-contracts/progress.md` |
| SH-12 | Sprawdzić `docker compose up --build` całego stosu przez OrbStack (Qdrant już działa: 127.0.0.1:6333, v1.16.3) (rozbieżność ADR #7) | Done | 2026-11-29: codex · OrbStack, `docker compose -p ragger up --build -d` PASS; backend healthy, frontend/proxy `/health` i Qdrant `/readyz` HTTP 200; bez zmian kodu |
| ING-01 | Upload wielu PDF w jednej paczce + kolejka w procesie + job per plik + postęp przez SSE | Done | 👤 cursor · review-3: SSE subscribe-first, restart→interrupted, chunks 503 po utracie indeksu |
| ING-02 | Docling → Markdown z nagłówkami i tabelami, bez OCR (OCR jako wariant benchmarku) | Done | 👤 cursor · 2026-11-29: `ingest_pdf`, `do_ocr=False` domyślnie, job `backend-ingest`, fixture CI (D-24); job usunięty z CI (D-149) |
| ING-03 | Chunking strukturalny: sekcje, tabele w całości (duże wierszami z nagłówkami kolumn), ścieżka „dokument › sekcja” w chunku | Done | 👤 cursor · 2026-11-29: review 2 REV-09…13; testy jednostkowe w CI; `page`/`page_end` (D-06, D-101) |
| ING-04 | Lematyzacja spaCy (PL) dla BM25: tekst chunków i zapytania | Done | 👤 codex · MVP · ING-03 (D-22) · 2026-11-30: PR #16 (`fda612c`) — `bm25.py`: lematyzacja spaCy `pl_core_news_sm` wspólna dla tekstu chunków i zapytań, trwałe wagi TF BM25 |
| ING-05 | Metadane chunka: dokument, strona, sekcja, typ (tabela/tekst), hash; idempotentny re-ingest i usuwanie | Done | 👤 cursor · R0: metadane w `structural_chunks` + idempotentny upsert `MemoryChunkIndexer`; usuwanie poza zakresem R0 |
| ING-06 | Treść dokumentów zawsze jako dane, nie instrukcje (ochrona przed injection) | Done | 👤 cursor · MVP · ING-03 · 2026-11-30: PR #81 scalony (`6a42ac0`) — koperta JSON `ragger_retrieval_context_v1` z polami `*_untrusted` w `/v1/answer`, prompt `answer.md` traktuje je jako dane; PR #80 + #82 — 7 testów abuse (wrogi tekst w kanale danych, brak fałszowania źródeł i formatu). Poza przyrostem: Drex `noul` (tekst dokumentu w `instructions`, wymaga kontraktu Drex API), pełny GR D-117 |
| IDX-01 | Kolekcja Qdrant: named vectors `dense` (1024) + `sparse` (BM25, modyfikator IDF), indeksy payload (ACL, dokument) | Done | 👤 codex · MVP · SH-07 · 2026-11-30: PR #16 (`a6cbd55`) — `qdrant.py` + `contracts/qdrant.json`: named vectors `dense` (1024) i `sparse` z modyfikatorem IDF, indeksy payload ACL; niezgodna kolekcja nigdy nie jest odtwarzana |
| IDX-02 | Embeddingi `baai/bge-m3` przez OpenRouter (ingest i zapytania), cache embeddingów zapytań | Done | 👤 codex · MVP · IDX-01 (D-46) · 2026-11-30: PR #16 (`fda612c`) — `embeddings.py`: `baai/bge-m3` przez OpenRouter, cache LRU embeddingów zapytań, bez automatycznych retry płatnych wywołań; `indexing.py` embeduje chunki |
| IDX-03 | Zapytanie batch: BM25 i kNN (top `RETRIEVAL_TOP_K`, D-129) z filtrem ACL | Done | 👤 codex · MVP · IDX-02, ING-04 · 2026-11-30: PR #16 — top 50; **2026-12-10: D-129 → top 30** (`RETRIEVAL_TOP_K`) |
| IDX-04 | RRF w kodzie (k=60, wagi 1/1) → top 30; pozycje z obu list w trace'ie | Done | 👤 codex · MVP · IDX-03 (D-49) · 2026-11-30: PR #16 — `search.py`: RRF k=60, wagi 1/1, top 30, stabilne rozstrzyganie remisów; pozycje z obu list we fragmentach |
| IDX-07 | Obiekt śladu etapów: lista kandydatów (ID, rank, score, P) po każdym etapie, zwracana w trybie debug i zapisywana w trace'ie | Done | 👤 codex · MVP · IDX-04 · 2026-11-30: backend (`trace` przy `?debug=true`) na `main`; PR #59 scalony (`9f3a257`) — UI wyszukiwania pokazuje `SearchStageTrace`. Zapis w trace'ie Langfuse (spany per etap) — QA-01, poza tym zadaniem |
| AUTH-04 | Pole ACL (`owner_id`, `group_ids`) w każdym punkcie Qdrant i filtr w każdym zapytaniu od pierwszego dnia | Done | 👤 codex · R0 · IDX-01; jeden lokalny właściciel, pole i filtr od pierwszego dnia; **obowiązkowy test integracyjny na prawdziwym Qdrant z próbą cudzego `owner_id`/`group_id`** (D-02, D-116) · 2026-11-30: PR #16 (`a6cbd55`) — `owner_id`/`group_ids` w każdym punkcie, filtr w każdym zapytaniu; `tests/test_qdrant.py::test_acl_real_qdrant` na prawdziwym Qdrant (cudzy `owner_id`/`group_id` → pusty wynik; CI wymaga `QDRANT_TEST_URL`) pokrywa D-116 |
| API-11 | `POST /v1/search` w R0: SSE od startu (`text/event-stream`: zdarzenia `stage` + `result`, D-114) i JSON jako drugi tryb; BM25 ‖ kNN → RRF w kodzie, w każdym fragmencie pozycje i score z list BM25, kNN i RRF (D-113); grupa spoza uprawnień → 403 + log bezpieczeństwa (D-115); bez klucza (localhost) | Done | 👤 codex · R0 · IDX-04 · 2026-11-30: PR #16 (`5beb0e1`) — `search_api.py`: JSON i SSE (`stage` + `result`), grupa spoza uprawnień → 403 + log `ragger.security` |
| UI-12 | Widok R0: upload PDF, status ingestu (SSE), lista chunków dokumentu, pytanie → wyniki strumieniowane z `/v1/search` (SSE) z pozycjami i score BM25 / kNN / RRF | Done | 👤 cursor · R0 · domknięcie luk verification UI-12 (scope, mock config, SSE limit, wyścig chunków); search do API-11; `feat/r0-ui` PR #5 · 2026-11-30: PR #52 scalony (`7a79efb`) — postęp ingestu SSE w Dokumentach (chipy etapów, hint otwierania strumienia) · 2026-11-30: Search/Dokumenty/SSE na `main` |
| UI-14 | Podział `App.tsx` na features, `api/http.ts` z `ApiError`, `AbortController` na zapytaniach, współdzielony mock API (dev + testy) zgodny z OpenAPI | Done | 👤 cursor · R0 · P1 · UI-12; `feat/r1-ui-shell` · specyfikacja UI usunięta z repo |
| UI-15 | Klient SSE: parser `fetch`+stream, backoff, fallback polling ingestu; POST search SSE; bez `Last-Event-ID` na ingest (snapshot) | Done | 👤 cursor · R0 · P1 · UI-14, SH-13; `feat/r1-ui-sse` |
| UI-16 | Shell i nawigacja docelowa (Szukaj, Dokumenty, Jakość, Admin), baner trybu lokalnego, pasek stanu usług | Done | 👤 cursor · R0 · P1 · UI-12; puste stany Jakość/Admin; 2026-11-30: PR #49 scalony (`d413238`) — zakładka Jakość pokazuje raport `golden-smoke-1pct` (hit@1/5/10 BM25/kNN/RRF) z `bench/reports/`, nie werdykt vs baseline (UI-06 nadal Planned); proxy Qdrant `/qdrant/readyz` |
| QA-03 | Format golden case (`expected_evidence` po dokumencie, stronie i cytacie, `expected_facts`, `reference_answer`, `must_abstain`, `query_class`, `kind`) + walidator | Done | 2026-11-29: `bench/` (`ragger-bench validate`), D-105–D-107 |
| QA-04 | Golden set: LLM generuje ~150 kandydatów ze stron zebranych dokumentów → weryfikacja w lokalnym widoku przeglądu (D-109) → cel 80–100 w `bench/golden/golden-v1.yaml` | Done | 👤 Filip (przegląd) · R0 · 2026-11-29: 150 kandydatów (48 wywołań, $0.3727, budżet < 1 USD); golden-v1 ROBOCZY = pierwsze 40 (`status: draft`, `review_status: pending`, D-119, zastępuje 100 z D-118); czeka na przegląd właściciela (`ragger-bench review`, http://127.0.0.1:8767) · **Blocked: czeka na przegląd właściciela** w `ragger-bench review` — narzędzia (generator, widok przeglądu, `promote`) są Done; agenci nie prowadzą tej pracy · **2026-12-06: przegląd właściciela zakończony** — 150 kandydatów: 74 zaakceptowane (table_lookup 24, colloquial 24, prose 18, multi_hop 8), 76 odrzuconych (m.in. pytania o numer strony / spis treści, błędne abstain); `golden-v1.yaml` zweryfikowany (`status: reviewed`). Dodatkowo na polecenie właściciela: 50 kandydatów `abstain` wygenerowanych (0,087 USD; łącznie golden 0,46 USD), sprawdzonych wyszukiwaniem w całym korpusie przez koordynatora — 20 zaakceptowanych (brak odpowiedzi w korpusie), 30 odrzuconych. **Razem 94 case'y, w tym 20 `must_abstain`.** |
| QA-05 | Dopasowanie dowodu do fragmentu (dokument + strona + znormalizowany cytat) | Done | 2026-11-29: `bench/` (`match_evidence`, granice cytatu, `SearchFragment` extra=ignore); niezależny review REV-01…09 |
| QA-20 | Zebranie dokumentów do pierwszego golden setu | Done | 2026-11-29: golden v1 = tylko PKO BP — 119 PDF / 660 stron w `dane/PKOBP/` (sha256 OK, D-98) |
| QA-23 | Ekstrakcja Docling korpusu PKO → `bench/corpus/pages/` | Done | 2026-11-29: 119/119 dokumentów, 660 stron (241 z tabelami, 11 prawie pustych → kandydaci na OCR); Docling 2.154.0 |
| QA-22 | `ragger-bench run`: golden v1 przez `/v1/search` → hit@1/5/10 i recall@k dla BM25, kNN i RRF; raport w repo | Blocked | 👤 Filip · R0 · 2026-11-29: część 1 — runner, ingest client, metryki, fake API, testy (sieć zablokowana); część 2 po API-11 na prawdziwym stosie · **Blocked: pełny `ragger-bench run` na golden v1 uruchamia wyłącznie właściciel** — runner, ingest client, metryki, fake API i smoke 1pct są Done (agenci: tylko `golden-smoke-1pct`) |
| QA-24 | Test: klucze (OpenRouter, Langfuse, Sentry, API) nie trafiają do logów, odpowiedzi API, eventów ani raportów bench — syntetyczny sekret w środowisku, sprawdzenie wyjść | Done | 2026-11-29: scalone z `feat/r0-qa24` |

### R1 — przyrost / R1

Gotowe, gdy: To samo zapytanie przechodzi przez Drex Max i Cohere, a bench pokazuje, na którym etapie ginie dowód.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| IDX-05 | Decider `noul` (pierwotnie Drex Max; od D-132 domyślnie Gemini Decisions, Drex Max opt-in): `noul` na każdego kandydata w jednym wywołaniu Decisions API; próg P(tak) = 0,75 (D-77), max 30 | Done | 👤 cursor · MVP · IDX-04 (D-47, D-48, D-50) · 2026-11-30: PR #26 scalony (`85b6c93`), CI zielone |
| IDX-06 | Cohere `rerank-5-fast` na wszystkich kandydatach, którzy przeszli Drex Max | Done | 👤 codex · MVP · IDX-05 (D-45, D-50) · 2026-11-30: PR #31 scalony (`1bffb15`), CI zielone |
| IDX-08 | Budżety czasu i fallbacki: bez Drex Max → Cohere na top 30; bez Cohere → kolejność Drex Max/RRF; oznaczenie w trace'ie | Done | 👤 cursor · MVP · IDX-06 · 2026-11-30: PR #30 scalony (`98b27ee`) — budżet 900 ms Drex Max, pass-through i `trace.drex_skipped`; gałęzie z Cohere (fallback Cohere top 30, bez Cohere → kolejność Drex/RRF) dopina IDX-06 (PR #31 scalony) |
| IDX-09 | Ustawienia lejka przed zapytaniem (D-123): panel UI + opcjonalne `pipeline` (etapy, decider Drex/Gemini/brak, allowlista modeli Decisions); Langfuse metadata; porównanie Drex vs Gemini | Done | P1 · IDX-05, UI-03 · 2026-12-09: PR #234 scalony; domyślnie `google/gemini-decision-1`; modele decyzyjne bez rozumowania z definicji |
| QA-06 | `ragger bench`: ślad dowodu na każdym etapie (`hit_*`, `rank_*`, `p_drex`, `hit_context`, `cited`) + lejek | Done | 👤 claude · MVP · QA-05, IDX-07 · 2026-11-30: PR #33 scalony (`368042d`) — `hit_*` w `golden-smoke-1pct`; pełny lejek i metryki per etap (QA-07) w zamkniętym PR #8 (poza kolejką; pełny bench = właściciel) |
| QA-07 | Metryki deterministyczne per etap: hit@1/5/10, recall@k, MRR, nDCG@10, precyzja filtra Drex Max, latencja, koszt | Done | 👤 claude · MVP · QA-06 · 2026-11-30: PR #36 scalony (`6898342`) — hit@k, MRR, nDCG w `golden-smoke-1pct`; pełne metryki per etap (precyzja filtra Drex, latencja, koszt, lejek) w zamkniętym PR #8 (poza kolejką; pełny bench = właściciel) |
| UI-13 | Lejek etapów w UI wyszukiwania: kto odpadł na Drex Max (P(tak)), pozycja po Cohere, fallbacki | Done | 👤 cursor · R1 · IDX-07, IDX-06 · 2026-11-30: PR #56 scalony (`83709cd`) — badge'e etapów (BM25, kNN, RRF, Drex, Cohere) z `stages` w Search |
| QA-08 | Werdykt per etap vs baseline z `main` (tolerancje, ≥3 case'y dobrze→źle) i raport z listą case'ów | Done | 👤 codex · MVP · QA-07 (D-38) · 2026-11-30: PR #54 scalony (`d8d6d4f`) — offline `compare baseline.json current.json` dla smoke 1 case, exit 1 przy regresji; zakres smoke. Pełny werdykt (tolerancje, ≥3 case'y dobrze→źle): PR #11 zamknięty bez merge (poza kolejką), wykonuje go właściciel po pełnym benchu; baseline `report.json` dopiero po stabilnym QA-22; zakres ≥3 case'ów i baseline z `main` — po scaleniu #11 i QA-22 · PR #58 scalony (`758bb05`) — „Porównaj vs baseline” w zakładce Jakość (offline, smoke; PASS/REGRESSION) |

### R2 — przyrost / R2

Gotowe, gdy: Pytanie w UI daje strumieniowaną odpowiedź z cytatami albo „nie wiem”, a trace jest w Langfuse.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| API-02 | `POST /answer` (SSE: najpierw cytowane fragmenty, potem tokeny) — `google/gemini-3.8-flash`, cytaty [n] + lista źródeł, jawne „nie wiem” | Done | 👤 claude · MVP · API-01 (D-26, D-28) · 2026-11-30: PR #39 (`3a25bd4`) stub, PR #47 scalony (`bb55a79`) — jedno wywołanie OpenRouter Gemini 3.8 Flash na ≤5 autoryzowanych fragmentach; SSE `fragments` → `answer` → `done`; cytaty walidowane, źródła z zaufanych metadanych; brak klucza, błąd dostawcy lub niepoprawny wynik → bezpieczne „nie wiem”, bez retry. Poza przyrostem: streaming tokenów, rozszerzanie do sekcji, walidacja semantyczna (entailment) |
| API-08 | „Nie wiem” bez LLM: brak kandydatów po Drex Max albo niski score Cohere; próg na case'ach `must_abstain` | Done | 👤 claude · MVP · API-02 (Q-25) · brak kandydatów ⇒ bez LLM (PR #47) · MVP thin · PR #113 scalony (`e03bb7f`) — `ANSWER_MIN_RERANK_SCORE` (0..1, opcjonalny): słaby Cohere → „Nie wiem.” bez LLM; nie przy `rerank_skipped`. **Domyślnie wyłączone** (kalibracja `must_abstain`, właściciel). **Bez** leksykalnej bramki salient-term↔chunk (wycofane po #174 — retrieval + LLM) |
| API-10 | Kontekst LLM: sekcja-rodzic znalezionych chunków (small-to-big), bez sąsiadów; warianty ±1 sąsiad i cały krótki dokument w benchmarku | Done | 👤 claude · MVP · API-02 (D-102) · 2026-11-30: PR #60 scalony (`df74140`) — `parent_section` w kontekście LLM `/v1/answer`, gdy `Fragment.section` ustawione, bez sąsiadów. Follow-up: pełny tekst sekcji w payloadzie; warianty ±1 sąsiad i cały krótki dokument w benchmarku |
| QA-01 | Langfuse Cloud: logujemy wszystko — trace per zapytanie i rozmowę, span per etap z kandydatami, czasem, kosztem i wersjami promptów | Done | 👤 codex · MVP · IDX-07 (D-31, D-35, D-76) · PR #38 oraz przyrost R2: jeden trace z pytaniem i X-Trace-Id dla Search i Answer (w tym fan-out), czasy i kandydaci etapów, model, usage i koszt według odpowiedzi OpenRoutera, identyfikacja promptu odpowiedzi. Eksport best-effort po odpowiedzi. Poza przyrostem: grupowanie wielu tur w sesję rozmowy, pełna treść fragmentów i odpowiedzi; podpięcie drex_noul i sędziów w QA-02. |
| QA-02 | Prompty w Langfuse (`answer`, `drex_noul`, sędziowie): pobieranie po etykiecie, cache, fallback z repo | Done | 👤 claude · MVP · QA-01 (D-32, D-40) · 2026-11-30: PR #63 scalony (`292698e`) — `PromptLoader` (repo-first `prompts/*.md`, opcjonalny fetch Langfuse po etykiecie `production`, cache w pamięci, fallback z repo); podpięty `answer`. Poza przyrostem: `drex_noul` (tylko stub w repo, bez podpięcia do Drex) i prompty sędziów |
| UI-03 | Playground: pytanie → strumieniowana odpowiedź z cytatami + **lejek etapów** (BM25, kNN, RRF, Drex Max z P(tak), Cohere) z pozycjami i score'ami | Done | 👤 cursor · MVP · API-02, IDX-07 · 2026-11-30: PR #40 scalony (`ab60553`) — zakładka Answer: stub `POST /v1/answer`, SSE, `trace_id`; PR #46 scalony (`1d7aecd`) — UX Answer pod SSE (fazy retrieval → generating, ładowanie, panel błędu, gotowość na ramki `token`; backend nadal stub); PR #51 scalony (`c01480f`) — klikalne cytaty `[n]` przewijają do fragmentu źródła; lejek etapów w playgroundzie jeszcze nie · 2026-11-30: playground = zakładka Answer + Search z badge'ami etapów i `SearchStageTrace` (#40, #46, #51, #56, #59) · 2026-03-06: UX mniej scrolla — wyniki nad diagnostyką, lejek/IDX-07/UI-05/ACL w `<details>` + localStorage (`feat/search-answer-collapsible`) · 2026-12-06: BM25‖kNN side-by-side, leniwa treść przez `GET /v1/chunks/{id}` (D-122), sort RRF/Drex, sekcje Dokumenty/Odpowiedź/Czasy/Ocena |
| UI-05 | Kciuk 👍/👎 i „dodaj do golden setu” w playgroundzie; link do trace'u w Langfuse | Done | 👤 cursor · MVP · UI-03, QA-01 · 2026-11-30: PR #43 scalony (`73c7fa0`) — 👍/👎 w Search, zapis tylko w `localStorage`; brak „dodaj do golden setu” i linku do trace'u w Langfuse · MVP thin · 2026-11-30: PR #112 scalony (`709c637`) — po Search i Answer panel „Dodaj do golden setu”: wybór fragmentu, szkic w `localStorage` albo pobranie JSON (`playground-draft-v1`) do uzupełnienia w `ragger-bench review`; link Langfuse (`TraceIdLine`, #65) i 👍/👎 (#43) już były · R2 wycinek linku · 2026-12-06: `feat/ui05-langfuse-trace-link` — Search/Answer: „Otwórz w Langfuse” z `trace_id`/`X-Trace-Id`, host z `VITE_LANGFUSE_BASE_URL` (Compose/`npm run dev` mapują też `LANGFUSE_*`); bez public key = sam `trace_id`. Poza wycinkiem: bezpośredni zapis do golden setu (wymaga przeglądu właściciela); spany backendu = QA-01 (codex) |
| OPS-01 | Sentry: błędy serwisu i niedostępność OpenRoutera/Qdranta; test braku treści zapytań i dokumentów w eventach | Partial | RG-sentry-monitoring (opt-in, domyślnie wyłączony, allowlista metadanych, `docs/monitoring.md`); DSN ustawia właściciel · 👤 codex · SH-05 (D-42) · 2026-11-30: decyzja właściciela — Sentry poza zakresem; PR #10 zamknięty bez scalenia. Brak monitoringu błędów = jawna luka gotowości produkcyjnej |

### R3 — przyrost / R3

Gotowe, gdy: SimplyBot z kluczem API dostaje fragmenty tylko ze swojej grupy, a test kontraktu pilnuje OpenAPI.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| API-01 | `POST /search` (SSE: fragmenty po kolejnych etapach) + `trace_id`; OpenAPI jako kontrakt | Done | 👤 codex · R3 · API-11, AUTH-06; stabilny kontrakt `docs/api/search.openapi.yaml` + SSE + test kontraktu (D-13) · 2026-11-30: `docs/api/search.openapi.yaml` + SSE + `trace_id` na `main` (`search_api.py`, test kontraktu) |
| AUTH-01 | Schemat SQLite: users, groups, memberships, documents, ingest_jobs, api_keys; migracje | Done | 👤 claude · R3 · w R3: `api_keys` + grupy; users/memberships w R4 (D-04) · 2026-11-30: PR #12 — grupy i klucze per aplikacja (hash, rotacja, odwołanie) |
| AUTH-06 | Klucze API per aplikacja przypisane do grup, zakresy `read`/`write`; rotacja, odwołanie, rate limit | Done | 👤 codex · R3 · AUTH-01; grupy zakładane z CLI, UI w R4 (D-12) · 2026-11-30: PR #12 — limit nieudanych prób, okno rotacji, `ragger-admin` CLI |
| API-04 | Egzekwowanie sesji i kluczy API na wszystkich endpointach | Done | 👤 codex · R3 (klucze) / R4 (sesje) · AUTH-06 · 2026-11-30: PR #89 scalony (`18512e4`) — Bearer (`read`/`write`) na `/v1/documents` i jobach; bez `RAGGER_API_KEY_PEPPER` ingest otwarty jak w R0, z pieprzem wymagany jak search. Sesje użytkowników (UI) → R4 · audyt tras (każdy endpoint sklasyfikowany i egzekwowany, 26 operacji): PR #131 scalony (`f3f2d2d`, `test_route_auth_audit.py`) |
| AUTH-07 | Testy: user nie widzi cudzych dokumentów przez search, answer, MCP ani klucz API | Done | 👤 claude · R3 (klucze, ACL) / R4 (sesje) · AUTH-04, AUTH-06 · 2026-12-01: PR #159 scalony (`5af6fae`) — **Done thin (wycinek): izolacja kluczy API w `/v1/search` i `/v1/answer`** (`test_auth07_acl_isolation.py`): dwa klucze z rozłącznymi grupami retrievują wyłącznie ze swoją grupą (bez `owner_id`), cudza grupa (sama lub w mieszance) → 403 `forbidden_group` przed retrievalem bez zdradzania grupy/klucza, `scope` tylko zawęża, `owner_id` w body → 400, `acl_filter` klucza zawiera tylko jego grupy (scope = AND); sprawdzone mutacją. Implementacja sesji (#161 search/answer, #170 ingest) — poza tym wycinkiem testów. **Domknięte w #189 (2026-12-01)**: ACL katalogu `GET /v1/documents` (+ detail/chunks/ingest → 404 dla cudzej grupy) — klucze `test_auth07_catalog_acl.py` (d5f1274), sesje `test_session_catalog_acl.py`; `/v1/answer` na prawdziwym Qdrant: `test_auth07_answer_qdrant.py` (marker `integration`, `QDRANT_TEST_URL`; dwa klucze/grupy → w SSE i w prompcie LLM tylko własne fragmenty, cudza grupa w `scope` → 403 bez wywołania LLM, cudzy `doc_ids` → abstain; sprawdzone mutacją filtra ACL). **Nadal otwarte**: MCP — API-05 zostaje Planned, test izolacji przez MCP po jego powstaniu (wiersz AUTH-07 nie jest w pełni Done do tego czasu) |

### R4 — przyrost / R4

Gotowe, gdy: Dwóch użytkowników widzi tylko swoje dokumenty i dokumenty swoich grup.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| AUTH-02 | Logowanie login + hasło (argon2, sesja w cookie); pierwszy admin z CLI; zmiana własnego hasła | Done | MVP · AUTH-01 (D-01) · 2026-12-01: PR #141 scalony (`a499aa5`) — tabele `users` + `user_sessions` (migracja 11), argon2id, w sesji tylko SHA-256 tokenu; `POST /v1/auth/login`, `/logout`, `GET /v1/auth/me`, `POST /v1/auth/change-password` (cookie `ragger_session`, HttpOnly, SameSite=Lax; limit 10 błędów/min/IP); bootstrap pierwszego admina z `ADMIN_LOGIN`/`ADMIN_PASSWORD` (≥12 znaków, tylko gdy brak userów); CLI `ragger-admin user create\|set-password\|list`; `require_admin_session` akceptuje sesję usera z rolą admin (zwykły user → 403) |
| AUTH-03 | Admin: zakładanie użytkowników i reset haseł | Done | MVP · AUTH-02 (D-18) · 2026-12-01: PR #146 scalony (`5dc682f`) — `GET`/`POST /v1/admin/users` (login, hasło ≥12 znaków, rola `admin`\|`user`; 409 `login_taken`), `POST /v1/admin/users/{id}/password` (reset bez obecnego hasła, kończy wszystkie sesje użytkownika; 404 `unknown_user`); gate `require_admin_session` (zwykły user → 403); `UserStore.set_password_by_id`; kontrakt w `docs/api/admin.openapi.yaml`, trasy w audycie API-04. Poza zakresem: zmiana roli i usuwanie kont |
| AUTH-05 | Grupy: admin zakłada i przypisuje członków; członek wrzuca dokumenty do swoich grup | Done | P1 · AUTH-03 (D-03, D-29) · 2026-12-01: PR #154 scalony (`ed137f3`) — API członkostwa: migracja 12 (tabela `memberships`, FK z CASCADE), `UserStore.add_member`/`remove_member`/`list_members`/`user_group_ids`, `GET /v1/admin/groups/{group_id}/members`, `PUT`/`DELETE …/members/{user_id}` (idempotentne, 204; 404 `unknown_group`/`unknown_user`), tylko sesja admina; OpenAPI + audyt tras. UI członkostwa: PR #157 scalony (`57a1899`) — panel „członkowie grup” w `AdminFeature`. ACL sesji: PR #161 scalony (`edc70ce`) — memberships w ACL `/v1/search` i `/v1/answer`; PR #170 scalony (`fe9c550`) — sesja na trasach ingest/katalog, `group_ids` z członkostwa przy uploadzie. **Done** (pełny zakres zadania R4) |
| UI-01 | Logowanie i zmiana własnego hasła | Done | MVP · AUTH-02 (D-11) · 2026-12-01: PR #140 scalony (`57bcaa3`) — sekcja nav **Konto**, `LoginPanel`, `ChangePasswordPanel`, `UserBar` (login + Wyloguj), klient `authClient.ts` na `/v1/auth/*` (`credentials: include`), testy Vitest; poprawka mapowania 403 `invalid_current_password` (`d5d1381`). Login admina z env (`/v1/admin/login`) bez zmian |
| UI-04 | Panel admina: użytkownicy i reset haseł (MVP); grupy i klucze API (P1) | Done | MVP/P1 · AUTH-03, AUTH-05 · 2026-12-01: PR #150 scalony (`60f4e74`) — MVP: panel „Użytkownicy i hasła” w `AdminFeature` (lista kont, nowy użytkownik, reset hasła z potwierdzeniem; komunikaty PL dla 403/409/404/503), klient `adminClient.ts`, testy Vitest. Grupy, aplikacje, klucze i prompty w panelu już istniały (Faza B); przypisywanie członków do grup → AUTH-05 |

### R5 — przyrost / R5

Gotowe, gdy: Nowa wersja dokumentu podmienia chunki bez przestoju, a usunięty dokument znika z wyszukiwania.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| API-03 | API indeksowania wg `docs/ingest-api.md`: `POST/PUT /v1/documents` (wiele plików, `target`, `external_id`), katalog, chunki, ślad ingestu, kosz/przywrócenie/purge, joby + SSE, `Idempotency-Key` | Done | MVP thin · 2026-11-30: PR #84 scalony (`565ac22`) — katalog `GET /v1/documents` (`include_deleted`) i `GET /v1/documents/{doc_id}`, kosz/restore/purge (#79), joby + SSE, ślad ingestu (#74; `GET /v1/documents/{doc_id}/ingest`, PR #87 `cb1869a`), chunki. `Idempotency-Key` na `POST /v1/documents`: PR #127 scalony (`38fdc6d`) — powtórzone żądanie z tym samym kluczem i plikami zwraca ten sam wynik (`Idempotency-Replayed: true`) bez nowych jobów, inne pliki → 422 `idempotency_key_reuse`, klucz per wywołujący, wygasa po 24 h. **`PUT /v1/documents/{doc_id}`** (wycinek ING-09): PR #171 scalony (`bdf7057`) — jeden plik `file`, 202 `queued` + `version`/`replaces_version` albo `unchanged`; poza wycinkiem: wiele plików w `PUT`, `external_id` · **`target` na `POST /v1/documents`** (F1): PR #194 scalony (`8bc2998`) — `owner` / `group:<id>` / `group_id` / JSON, 403 `target_forbidden` · UI: klient wysyła `Idempotency-Key` (UUID na paczkę) i pokazuje `batch_id` — PR #128 scalony (`6ecdfa8`) · filtry katalogu `status` (status ostatniego ingestu, nieznany → 422) i `q` (podciąg nazwy pliku lub tytułu, bez rozróżniania wielkości liter) na `GET /v1/documents`, łączą się z `include_deleted` — PR #144 scalony (`a10372b`). F1: `target=my` i `target=group` zawężają katalog zgodnie z ACL użytkownika lub klucza API |
| API-06 | `POST /v1/records`: indeksowanie danych bez pliku (rekordy `external_id`, `title`, `text`, `metadata`), upsert po `external_id` | Done | P1 · API-03 (D-60) · 2026-11-30: PR #91 scalony (`96c8424`), wycinek — `POST /v1/records` (jeden chunk na rekord, upsert po `external_id`, `unchanged`, kosz → 409, 503 przy błędzie indeksu; tabela `record_keys`, migracja v7). Poza wycinkiem: `metadata` (422), `target`/grupy, dzielenie długich rekordów (R5) |
| API-07 | Testy kontraktu API indeksowania: paczka z błędnym plikiem, ta sama nazwa → nowa wersja, ten sam hash → `unchanged`, kosz → brak w wyszukiwaniu | Done | MVP · R0 · 2026-11-30: PR #85 scalony (`914e41b`) — `test_api07_ingest_contract.py`: paczka z błędnymi plikami nie blokuje reszty, kosz → brak w katalogu + 409 na chunkach, `searchable` po trash/restore. `unchanged` ma testy kontraktu od #119 (`test_ingest_unchanged.py`), `Idempotency-Key` od #127. PR #129 scalony (`0210a53`): kosz → brak w **wyszukiwaniu** na prawdziwym Qdrant (`test_trash_search_qdrant.py`: ukrycie i przywrócenie tylko tego dokumentu, dense i sparse; restore nie poszerza dostępu; purge usuwa punkty; nieznany dokument nic nie zmienia; test pada po usunięciu filtru `searchable`). **ING-09 (2026-12-01):** `test_ingest_post_dedup.py` — ta sama nazwa → ten sam `doc_id` i `version`/`replaces_version`; od F1 (#194) dedup tylko w obrębie tego samego miejsca (`target`) |
| ING-07 | Profile chunkowania: struktura+small-to-big (aktywny domyślny), stały rozmiar, contextual retrieval LLM; warianty do porównania tworzone na żądanie w osobnych kolekcjach | Planned | MVP · ING-03 (D-88, D-101) |
| ING-08 | Ślad kroków ingestu per job: etap, czas, liczby (strony, tabele, chunki, tokeny), ostrzeżenia (strony bez tekstu → sugestia OCR), koszt embeddingów | Done | MVP · etap/czas/liczby w `JobStatus.trace` (SSE/GET) · 2026-11-30: PR #74 scalony (`c800609`) — `JobStatus.trace` (kroki `parsing`/`chunking`/`indexing`: `duration_ms`, strony/tabele/chunki, ostrzeżenie `pages_without_text`), zapis w SQLite (migracja v4), na istniejącym zdarzeniu SSE `status` · UI: ostrzeżenia śladu (np. strony bez tekstu) na karcie pliku podczas ingestu, PR #122 scalony (`0a52f79`) |
| ING-09 | Wersje dokumentu: stabilne `doc_id`, wykrycie tej samej nazwy w tym samym miejscu, hash → no-op, ingest obok + atomowa podmiana chunków, historia wersji | Done | MVP · ING-05 (D-56) · 2026-11-30: wycinek: PR #119 scalony (`84ee569`) — „ten sam hash → no-op”: `POST /v1/documents` z tą samą nazwą i treścią co aktywny (nie w koszu), w pełni zaindeksowany dokument właściciela zwraca `status: unchanged` + `doc_id` bez nowego joba i bez zapisu; nieudany lub trwający ingest jest ponawiany; UI pokazuje „bez zmian” z przejściem do dokumentu. **Wycinek `PUT`:** PR #171 scalony (`bdf7057`) — `PUT /v1/documents/{doc_id}` z polem `file`: stały `doc_id`, kolejny job ingestu, przed indeksem usunięcie starych chunków dokumentu; ten sam hash co ukończona wersja → `unchanged`; ingest w toku → 409 `document_not_ready`; testy `test_ingest_put_version.py`, OpenAPI. **2026-12-01 (H4):** dedup `POST` po nazwie (lokalny owner, bez kosza) → ten sam `doc_id`; katalog i `GET /v1/documents/{doc_id}` z `version` + `version_history`; UI katalogu — kolumna wersji i „Zastąp nową wersją”; testy backend `test_ingest_post_dedup.py`, frontend katalog + `replaceDocumentVersion`. **F1 (#194):** dedup nazwa/hash tylko w tym samym miejscu (`target`) — upload tej samej nazwy do innej grupy nie wersjonuje cudzego dokumentu. **Poza MVP:** `external_id` (R5), przywrócenie z kosza nową wersją, pełna lista historii w UI-08 |
| ING-10 | Kosz: `deleted_at` + wykluczenie z wyszukiwania, przywracanie bez ingestu, sprzątanie po 30 dniach (plik, metadane, chunki); testy na brak osieroconych chunków | Done | MVP · ING-05 (D-55, D-61) · 2026-11-30: PR #79 scalony (`cd9c1ea`) · UI trwałego usuwania z kosza (purge): PR #124 scalony (`2ccd36c`) · test kosz → brak w wyszukiwaniu na prawdziwym Qdrant: PR #129 (`0210a53`) |
| ING-11 | Kolejka ingestu bez limitów: 2 joby równolegle, postęp, anulowanie joba | Done | MVP · cancel API + `queue_position` · 2026-11-30: PR #77 scalony (`3ff0c96`) — 2 joby równolegle, anulowanie, `queue_position` · UI kolejki ingestu (pozycja w kolejce + anuluj): PR #118 scalony (`1906e3c`) · poprawka typów testu po #118: PR #123 scalony (`0924f37`) |
| UI-02 | Upload wielu PDF naraz (przeciągnij i upuść), wybór miejsca: mój katalog / grupa (jedna lub kilka), status każdego pliku, akcja „Zastąp nową wersją” | Done | MVP · API-03, ING-09 (D-56, D-59) · MVP thin · 2026-11-30: PR #96 scalony (`9adc188`) — przeciągnij i upuść wielu PDF (filtr nie-PDF), status każdego pliku (SSE) już był. **2026-12-01:** „Zastąp nową wersją” w katalogu dokumentów (ING-09 H4). Wybór miejsca (mój katalog / grupa): PR #193 scalony (`133d8d0`) — `UploadTargetPicker`, pole `target` w multipart, grupy z `GET /v1/auth/me` · komunikat o pominiętych plikach nie-PDF przy upuszczeniu: PR #126 scalony (`513cb65`) · podpowiedź `Idempotency-Replayed` po uploadzie (z #128/#130): PR #130 scalony (`d964786`) |
| UI-07 | Katalog: moje dokumenty i dokumenty moich grup (admin: wszystkie); status, wersja, chunki, data; usuwanie z potwierdzeniem do kosza, zakładka „Kosz” z przywracaniem | Done | MVP · API-03, ING-10 (D-54, D-61) · MVP thin · 2026-11-30: PR #98 scalony (`da27a27`) — katalog `GET /v1/documents` ze statusem i datami, zakładki Aktywne / Kosz (`include_deleted`), usuń do kosza z potwierdzeniem, przywróć. **2026-12-01:** kolumna wersji i akcja „Zastąp nową wersją” (ING-09 H4). Dokumenty grup: kolumna „Miejsce” (#193), filtr API `target=my` albo `target=group` (#195); przełącznik UI „Wszystkie / Mój katalog / Dokumenty grup” (`CatalogListTargetPicker`, RG-ui-catalog-target-filter); poza wycinkiem: osobny widok admina · **wycinek:** kolumna liczby chunków (ze śladu ingestu), rozróżnienie `409 document_in_trash` vs ingest w toku — PR #130 scalony (`d964786`) |
| UI-08 | Podgląd dokumentu: kroki ingestu, lista chunków (strona, sekcja, typ, tokeny, lematy), podświetlenie chunka w Markdown z Docling, historia wersji | Done | MVP · ING-08, UI-07 (D-53) · MVP thin · 2026-11-30: PR #101 scalony (`54cb70f`) — panel „Ślad ingestu” (`GET /v1/documents/{id}/ingest`: kroki, czasy, metryki, ostrzeżenia), lista chunków z podglądem pełnego tekstu i szacowanymi tokenami. Poza wycinkiem: Markdown Docling z podświetleniem chunka, lematy z API, historia wersji (ING-09) |
| UI-10 | UI chunkowania: strategie dokumentu obok siebie, statystyki, wyniki benchmarku; wybór profilu głównego | Done | MVP · ING-07, UI-08 (D-101) · MVP thin · 2026-11-30: PR #105 scalony (`529221a`) — panel „Chunkowanie dokumentu”: karty strategii (D-101), profil główny tylko lokalnie (`localStorage`), statystyki z załadowanych chunków i ze śladu ingestu. Poza wycinkiem: realne warianty obok siebie (ING-07), wyniki benchmarku per profil, API wyboru profilu |
| QA-19 | Golden set a zmiany dokumentów: przy usunięciu lub nowej wersji sprawdzenie `expected_evidence` (cytat nadal na stronie?) i oznaczenie case'ów do przeglądu | Done | MVP · QA-05, ING-09 (D-55, D-56)  · raport CLI po zdarzeniu, automatyczny przy zmianie manifestu w CI; smoke offline PASS |
| OPS-02 | Snapshoty kolekcji Qdrant i aliasy do podmiany bez przestoju | Done | Faza J · #236 · CLI `ragger.qdrant_ops` + test integration · P1 · IDX-01 · runbook `docs/qdrant-restore.md` |

### R6 — przyrost / R6

Gotowe, gdy: Rozmowa z historią w UI, router odmawia pytań spoza zakresu, MCP odpowiada w kliencie.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| API-09 | Historia rozmowy: zapis rozmów w SQLite, pole `history` (ostatnie 5 tur) i przepisanie pytania na samodzielne | Done | MVP · API-02 (D-75, D-92) · 2026-11-30: PR #94 scalony (`48842d3`) — bezstanowy wycinek: niepuste `history` → OpenRouter przepisuje `query` na samodzielne przed retrieve/Drex/rerank, `rewritten_query` w odpowiedzi `/v1/search`. Dubel #95 zamknięty. Zapis rozmów (PR #100 scalony, `027a48a`): SQLite (migracja v8), `POST/GET/DELETE /v1/conversations`, `conversation_id` w `/v1/answer` (historia = ostatnie 5 wiadomości z bazy, rozmowa tylko właściciela — cudza → 404); GDPR: usuwanie rozmowy jest, retencji (TTL) i eksportu jeszcze nie ma |
| UI-09 | Czat Raggera jak ChatGPT: lista rozmów, powrót i usuwanie, odpowiedzi strumieniowane z cytatami, lejek etapów dla każdej odpowiedzi | Done | MVP · API-09 (D-92) · 2026-11-30: API gotowe (#100) — UI może użyć `/v1/conversations` i `conversation_id` · MVP thin · 2026-11-30: PR #103 scalony (`73b1648`) — zakładka Answer: lista rozmów, nowa, usuń, wczytanie wątku z SQLite (`/v1/conversations`, `conversation_id` w `/v1/answer`), na żywo cytaty, `rewritten_query` i skrócony lejek. Poza wycinkiem: pełny lejek SSE per odpowiedź, cytaty w historycznych turach, głos (UI-11) |
| RT-01 | Klasyfikacja Drex Max `choice` na 4 klasy: retrieve, decompose, clarify, refuse (chitchat = refuse); reguły dla oczywistości | Done | MVP · IDX-05 (D-91) · 2026-11-30: `backend/src/ragger/router.py` — reguły dla oczywistości (pozdrowienia/podziękowania → `refuse`, same znaki interpunkcyjne → `clarify`), reszta jednym pytaniem `choice` Drex Max (kształt wg dokumentacji OpenRouter Decisions API: `criteria` opcja→opis, odpowiedź `choice`/`probabilities`); brak klucza, timeout (2 s), błąd HTTP, odmowa lub nieznana klasa → `retrieve` ze `source=fallback`. Klasyfikator nie jest jeszcze podpięty (bramka = RT-02). Nie sprawdzone na żywym Drex (płatne): testy na mocku, potwierdzić w benchmarku RT-03 |
| RT-02 | Bramka: retrieve → pipeline; clarify → LLM grzecznie pyta, w czym pomóc; refuse → przyjazny komunikat o zakresie; decompose w MVP jak retrieve | Done | MVP · RT-01 (D-91) · 2026-11-30: bramka w `/v1/answer` (`answer_api.py`): `clarify` / `refuse` kończą się bez retrievalu i bez LLM stałym, uprzejmym komunikatem (`query_class` i `message` w `fragments`, tura zapisana w rozmowie); `retrieve` i `decompose` (MVP: to samo) idą normalną ścieżką. Router jest wołany tylko dla pytań bez historii (follow-up ma sens dopiero po przepisaniu — wtedy działają same reguły). `/v1/search` bez bramki (inne aplikacje, D-75). 2026-12-01: PR #145 — walidacja zakresu (403 `forbidden_group` + log bezpieczeństwa, 400 `invalid_scope`) biegnie też dla pytań zatrzymanych bramką (wspólny `validate_scope` z `/v1/search`; zatrzymane pytanie z obcą grupą nie zapisuje tury). Poza wycinkiem: komunikat `clarify` generowany przez LLM zamiast stałego tekstu; trafność klas — RT-03 |
| RT-03 | Trafność routera w benchmarku na `query_class` z golden setu | Done | MVP · RT-01, QA-06 · 2026-11-30: PR #108 scalony (`7b25d38`) — `ragger-bench router-eval <predykcje.json>` (offline: accuracy, precision/recall/F1 per klasa, macierz pomyłek, lista błędów, `--min-accuracy`) + roboczy zbiór `bench/golden/router-v1.yaml` (24 pytania, 6 na klasę, do przeglądu właściciela). Golden-v1 nie nadaje się do tej oceny: wszystkie 40 przypadków ma `query_class: retrieve`. Brakuje: przeglądu etykiet i rozszerzenia do ≥80, sondy produkującej predykcje z realnego routera (płatne wywołania Drex Max — uruchamia właściciel) oraz pierwszego pomiaru · MVP thin · PR #108 scalony (`7b25d38`); pomiar na żywym backendzie (`ragger-bench router` + sekcja Router w `run`, PR #109, `a94c72c`) jest na `main`, ale niewykonany na realnym Drex. Zostaje: przegląd etykiet `router-v1` i rozszerzenie do ≥80, pierwszy pomiar na realnym Drex (płatny) — **właściciel, nie praca agentów**; `decompose` nie jest odróżnialny na `/v1/answer` (backend zwraca `retrieve`) · przegląd etykiet `router-v1` również po stronie właściciela |
| RT-04 | Decomposition: LLM rozbija na maks. 3 podpytania, każde przez pełny pipeline (z własną klasą), odpowiedź w sekcjach, „nie wiem”/odmowa per część | Done | P1 · RT-03 (Q-24) · 2026-12-01: pełna implementacja scalona w PR #191 (`4dd226f`). `QuestionDecomposer` (#114) wpięty do `/v1/answer` dla klasy `decompose`: 2–3 samodzielne części, każda z klasyfikacją/bramką i pełnym scoped search (ACL, rewrite, BM25/kNN, RRF, Drex, rerank), progiem abstencji i generatorem. Bez rekurencji. 1 część/błąd dekomponera → stara ścieżka oryginalnego pytania. Historia: jeden rewrite przed routingiem, brak rewrite → dotychczasowa bramka regułowa. SSE `fragments → token* → answer → done`; `answer.sections` ma lokalne cytaty/abstencję, scalony tekst globalne cytaty zgodne z klientem; tokeny po walidacji każdej sekcji. Jedna tura rozmowy. Testy API offline ze stubami/MockTransport, bez live OpenRouter w CI. Retrieval failure → bezpieczny HTTP 503 przed SSE. Płatny benchmark trafności (RT-03/QA-22) pozostaje po stronie właściciela; do 3× pipeline |
| RT-07 | (Pomysł, P2) Sugestia zakresu: Gemini Decisions `choice` nad grupami i katalogami użytkownika → podpowiedź „szukaj w…” | Planned | P2 · RT-03 (D-73) |
| AG-01 | Przepisanie zapytania (mowa → tekst, liczby słownie, parafrazy) | Done | P1 · QA-08 (D-124) · #233: normalizacja zawsze + Haiku bez reasoning tylko voice/0 trafień; pomiar golden `colloquial` = właściciel |
| AG-02 | Pętla „szukaj → oceń wystarczalność (Gemini Decisions `noul`) → doprecyzuj”, maks. 3 kroki | In progress | P1 · AG-01 · #235 na `main` — `pipeline.agent.search_loop` (domyślnie wył.), D-126; Done po pomiarze właściciela |
| AG-03 | Weryfikacja ugruntowania odpowiedzi (Gemini Decisions `noul` per zdanie) | In progress | P1 · API-02 · #235 na `main` — `pipeline.agent.verify_grounding` (domyślnie wył.), D-126; Done po pomiarze właściciela |
| AG-04 | (P2) Graf encji i powiązań między dokumentami + wizualizacja w UI; ocena na pytaniach wieloskokowych | Planned | P2 · QA-16 (D-57) |
| API-05 | Serwer MCP (`search`, `answer`) po Streamable HTTP ze streamingiem | In review | P1 · `RG-mcp-server`: bezstanowy `POST /mcp`, Bearer read-scope, wspólne handlery i ACL; draft PR · API-02, AUTH-06, D-131 |
| UI-11 | Rozmowa głosowa w UI Raggera: własna implementacja (ElevenLabs STT/TTS, przerywanie) | Planned | P1 · UI-09 (D-90, D-103) |

### R7 — przyrost / R7

Gotowe, gdy: Werdykt nocnego benchmarku z sędziami LLM i pytaniami porównawczymi na golden v2.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| QA-09 | RAGAS + DeepEval: metryki kontekstowe na każdej liście kandydatów i metryki odpowiedzi; pełny przebieg ręcznie lub nocą | Planned | MVP · QA-06 |
| QA-10 | Sync golden setu: repo → dataset Langfuse; każdy przebieg = eksperyment z nazwą konfiguracji | In progress | Faza J · #236: CLI + dry-run + OTLP experiments na `main`; RG-qa10-langfuse-live: powtarzalna receptura 1 case + automatyczne porównanie QA-08 (`docs/eval/langfuse-live-smoke.md`); 2026-12-21 ślady przez OTLP z pełną treścią (D-138); odbiór live wymaga kluczy Langfuse właściciela · MVP · QA-01, QA-03 |
| QA-11 | Kalibracja sędziów LLM na 20 ręcznie ocenionych case'ach | Planned | MVP · QA-09 |
| QA-12 | Promptfoo: provider HTTP Raggera, prompty `langfuse://`, asercje faktów i cytatów | Planned | P1 · QA-02, QA-10 |
| QA-13 | Ocena online: LLM-sędzia na ~10% prawdziwych zapytań, score w Langfuse | Planned | P1 · QA-01, QA-11 |
| QA-14 | Kolejki adnotacji: odpowiedzi z 👎, rozbieżni sędziowie, kandydaci do golden setu | Planned | MVP · UI-05, QA-01 |
| QA-15 | Dashboard Langfuse: latencja i koszt per etap, fallbacki, rozkład P(tak), odsetek „nie wiem” | Done | P1 · QA-01 · 2026-12-07 Faza I thin (#231): receptura `docs/ops/langfuse-dashboard-qa15.md` + spany `search_outcome` / `answer_outcome` / `p_yes_values` (bez nowych sekretów); live smoke latencji PASS (p50 ~1,8 s; first BM25/kNN po warm-up 388 ms). Widgety Cloud UI — właściciel wg receptury |
| QA-16 | Porównanie wariantów w benchmarku: 5 modeli decyzyjnych, bez filtra, `rerank-5-pro`, `text-embedding-3-large`, parametry RRF | Planned | P1 · QA-08 (D-46, D-48) |
| QA-17 | Bramka w CI: podzbiór ~20 case'ów, metryki deterministyczne | Done | P1 · QA-08, SH-06 · 2026-12-09: właściciel **zatwierdził** progi hit@5 ≥ 0,75 i recall@5 ≥ 0,75 (równość przechodzi); bramka w CI na 20 ID; 2026-12-26: poza CI, uruchamiana lokalnie (D-149) |
| QA-18 | Eksperyment: Basal lokalnie vs Gemini Decisions | Planned | P1 · QA-16 (D-43) |
| QA-21 | Pytania porównawcze między bankami (`kind: comparison`): drugi bank w `dane/<Bank>/`, import, generacja, golden v2 | Planned | R7 · drugi bank (D-98) |
| UI-06 | Widok ostatniego werdyktu benchmarku (lejek per etap, case'y z regresją) | Planned | P1 · QA-08 |
| OPS-03 | Re-benchmark przed zmianą modelu lub promptu na `production` | Planned | P1 · QA-08 |
| OPS-04 | Cykl utrzymania: `agent-toolkit update/check`, `implementation-review`, archiwizacja zmian | Planned | SH-01 |

### R8 — przyrost / R8

Gotowe, gdy: spreparowany PDF z instrukcjami nie zmienia odpowiedzi ani wyników, a treść z PDF nie wykonuje się w żadnym widoku.

Ścieżka **GUARDRAILS (GR)**, odłożona poza R0 (D-117).

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| ING-06 | Treść dokumentów zawsze jako dane, nie instrukcje (ochrona przed injection) | Done | MVP thin: koperta JSON `*_untrusted` w `/v1/answer` (pełny GR D-117 osobno); PR #81, #80, #82; markdowny obraz lub link ze schematem w odpowiedzi LLM jest neutralizowany po stronie serwera (obraz usuwany, `[etykieta](url)` → `etykieta`, cytaty `[n]` zostają; PR #125 scalony (`2a27f46`), kanał wycieku przy prompt injection). Pozostaje GR: Drex `noul` (wymaga pomiaru), XSS w widokach (GR-01) |
| GR-01 | XSS w widokach z treścią PDF (review, UI chunków, playground): testy abuse z wrogim HTML/JS, CSP | Partial | RG-xss-csp: CSP i nagłówki (`frontend/vite/csp.ts`, dev i preview) + testy wrogiego HTML w `PlainText`; reszta GR odłożona (D-117); test API w `bench` |

## Komentarze

Najprościej: `python scripts/roadmap_server.py` i przycisk „+ komentarz” na karcie. Ręcznie: dopisuj komentarze do zadań poniżej, jeden na linię, w formacie
`- **ID-ZADANIA** (data, autor): treść`. Tablica pokaże je na karcie zadania.

- **SH-03** (2026-11-28, Filip): nie mam żadnego projektu - budujemy od nowa Raggera
- **QA-20** (2026-11-28, Filip): Dokumenty do pierwszego golden setu właściciel zaraz ogarnie (typ dokumentów jeszcze nieustalony, Q-45). Po dostarczeniu: ingest do grupy, generacja kandydatów (QA-04), weryfikacja.
- **QA-04** (2026-11-29, Claude): Narzędzia `bench/` gotowe: validate, import, extract, generate, review, promote. Korpus PKO zaimportowany do `bench/corpus/manifest.yaml`. Pytania `comparison` wymagają drugiego banku.
