# Ragger — roadmap

Kanoniczne źródło planu (agent-toolkit `planning-boards`). Tablica
`docs/roadmap-kanban.html` jest widokiem pochodnym. Uruchamiasz ją przez
`python scripts/roadmap_server.py` → http://127.0.0.1:8765/ (komentarze,
decyzje).

Wizja i rejestr decyzji: `docs/vision.md`. Pipeline, ewaluacja i Langfuse:
`docs/quality-vision.md`. Otwarte pytania: `docs/open-questions.md`.

**Cel:** samodzielny serwis RAG, który po prostu działa. Użytkownik wrzuca PDF-y
i pyta, a Ragger zwraca właściwe fragmenty z cytatami i odpowiedź albo
„nie wiem”. Każdy etap jest mierzony na golden secie. Lokalna pokazówka, a
wszystkie modele idą przez OpenRouter.

**Pipeline MVP:** BM25 (lematy spaCy) ‖ kNN (`baai/bge-m3`) → RRF (k=60) → top 30
→ Drex Max `noul` (próg) → Cohere `rerank-5-fast` na wszystkich ocalałych → top 5
→ `google/gemini-3.8-flash` z cytatami.

Statusy: `Planned` · `Ready` · `In progress` · `Blocked` · `Done`. W kolumnie
zależności `MVP` / `P1` oznacza zakres (D-19).
Ścieżki: `SH` fundament · `AUTH` konta i dostęp · `ING` ingest · `IDX` wyszukiwanie ·
`API` API · `UI` frontend · `QA` jakość i ewaluacja · `RT` router (P1) ·
`AG` agentic (P1) · `OPS` utrzymanie.

## Kamienie milowe

| ID | Kamień milowy | Status | Zależności |
|---|---|---|---|
| R-M0 | Fundament: repo, agent-toolkit, monorepo, CI, compose (MVP) | In progress | — |
| R-M1 | Konta, upload i ingest PDF (MVP) | Planned | R-M0 |
| R-M2 | Wyszukiwanie: BM25 ‖ kNN → RRF → Drex Max → Cohere (MVP) | Planned | R-M1 |
| R-M3 | Odpowiedź, API ze streamingiem, playground (MVP) | Planned | R-M2 |
| R-M4 | Ewaluacja: golden set, ślad dowodu per etap, Langfuse (MVP) | Planned | R-M2 |
| R-M5 | Integracje: grupy w UI, klucze API, SimplyBot, MCP, bramka CI (P1) | Planned | R-M3, R-M4 |
| R-M6 | Router zapytań i warstwa agentowa (P1) | Planned | R-M4 |

## Zadania

### SH — fundament / R-M0

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| SH-01 | Repo + agent-toolkit `init/install/setup/check` (backend) | Done | 2026-11-28; `check: clean` |
| SH-02 | Zbudować indeks Graft (`npx -y @nanonets/graft build`) | Blocked | Wymaga uruchomienia przez właściciela |
| SH-03 | Wcześniejsze podejście do RAG właściciela | Done | 2026-11-28: brak, budujemy od nowa |
| SH-04 | `problem-framing` + ADR: stack, granice serwisu, budżet latencji, kontrakt API | In progress | MVP · szkic: `docs/adr/0001-stack-and-service-boundaries.md`, `docs/api/search.openapi.yaml`; czeka na potwierdzenie ADR i Q-47 |
| SH-05 | Szkielet monorepo: `backend/` (uv, Python 3.12, FastAPI, src layout, ruff/mypy/pytest) + `frontend/` (React + Vite + Tailwind) | Planned | MVP · SH-04 (D-27) |
| SH-06 | CI: Gitleaks + lint/format/type/test dla backendu i frontendu; diagnoza: GitHub nie tworzy żadnych runów (0 runów, brak check suite github-actions) — do sprawdzenia billing/blokada Actions na koncie | Blocked | MVP · SH-05; właściciel sprawdza github.com/settings/billing |
| SH-07 | `docker-compose`: Qdrant (przypięta wersja, wolumen, dashboard tylko na localhost:6333) + backend + frontend | Planned | MVP · SH-05 (D-16, D-53) |
| SH-08 | `.env.example`: `OPENROUTER_API_KEY`, `LANGFUSE_*`, `SENTRY_DSN`; bez sekretów w repo | Planned | MVP · SH-05 |
| SH-09 | Diagram Archify `docs/architecture/overview.*` | Done | 2026-11-28; aktualizowany po decyzjach |
| SH-10 | `docs/testing-strategy.md` (`test-strategy`): ryzyka, abuse case (cudze dokumenty, injection w PDF) | Planned | MVP · SH-04 |

### AUTH — konta i dostęp / R-M1, R-M5

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| AUTH-01 | Schemat SQLite: users, groups, memberships, documents, ingest_jobs, api_keys; migracje | Planned | MVP · SH-05 (D-04) |
| AUTH-02 | Logowanie login + hasło (argon2, sesja w cookie); pierwszy admin z CLI; zmiana własnego hasła | Planned | MVP · AUTH-01 (D-01) |
| AUTH-03 | Admin: zakładanie użytkowników i reset haseł | Planned | MVP · AUTH-02 (D-18) |
| AUTH-04 | Pole ACL (`owner_id`, `group_ids`) w każdym punkcie Qdrant i filtr w każdym zapytaniu od pierwszego dnia | Planned | MVP · IDX-01 (D-02) |
| AUTH-05 | Grupy: admin zakłada i przypisuje członków; członek wrzuca dokumenty do swoich grup | Planned | P1 · AUTH-03 (D-03, D-29) |
| AUTH-06 | Klucze API per aplikacja przypisane do grup, zakresy `read`/`write`; rotacja, odwołanie, rate limit | Planned | P1 · AUTH-05 (D-12) |
| AUTH-07 | Testy: user nie widzi cudzych dokumentów przez search, answer, MCP ani klucz API | Planned | MVP (ACL) / P1 (klucze) · AUTH-04 |

### ING — ingest PDF / R-M1

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| ING-01 | Upload wielu PDF w jednej paczce + kolejka w procesie + job per plik + postęp przez SSE | Planned | MVP · AUTH-01 (D-05, D-23, D-59) |
| ING-02 | Docling → Markdown z nagłówkami i tabelami, bez OCR (OCR jako wariant benchmarku) | Planned | MVP · ING-01 (D-24) |
| ING-03 | Chunking strukturalny: sekcje, tabele w całości (duże wierszami z nagłówkami kolumn), ścieżka „dokument › sekcja” w chunku | Planned | MVP · ING-02 (D-06) |
| ING-04 | Lematyzacja spaCy (PL) dla BM25: tekst chunków i zapytania | Planned | MVP · ING-03 (D-22) |
| ING-05 | Metadane chunka: dokument, strona, sekcja, typ (tabela/tekst), hash; idempotentny re-ingest i usuwanie | Planned | MVP · ING-03 |
| ING-06 | Treść dokumentów zawsze jako dane, nie instrukcje (ochrona przed injection) | Planned | MVP · ING-03 |
| ING-07 | Profile chunkowania: struktura+small-to-big (aktywny domyślny), stały rozmiar, contextual retrieval LLM; warianty do porównania tworzone na żądanie w osobnych kolekcjach | Planned | MVP · ING-03 (D-88, D-101) |
| ING-08 | Ślad kroków ingestu per job: etap, czas, liczby (strony, tabele, chunki, tokeny), ostrzeżenia (strony bez tekstu → sugestia OCR), koszt embeddingów | Planned | MVP · ING-05 (D-53) |
| ING-09 | Wersje dokumentu: stabilne `doc_id`, wykrycie tej samej nazwy w tym samym miejscu, hash → no-op, ingest obok + atomowa podmiana chunków, historia wersji | Planned | MVP · ING-05 (D-56) |
| ING-10 | Kosz: `deleted_at` + wykluczenie z wyszukiwania, przywracanie bez ingestu, sprzątanie po 30 dniach (plik, metadane, chunki); testy na brak osieroconych chunków | Planned | MVP · ING-05 (D-55, D-61) |
| ING-11 | Kolejka ingestu bez limitów: 2 joby równolegle, postęp, anulowanie joba | Planned | MVP · ING-01 (D-95, D-104) |

### IDX — wyszukiwanie / R-M2

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| IDX-01 | Kolekcja Qdrant: named vectors `dense` (1024) + `sparse` (BM25, modyfikator IDF), indeksy payload (ACL, dokument) | Planned | MVP · SH-07 |
| IDX-02 | Embeddingi `baai/bge-m3` przez OpenRouter (ingest i zapytania), cache embeddingów zapytań | Planned | MVP · IDX-01 (D-46) |
| IDX-03 | Zapytanie batch: BM25 top 50 i kNN top 50 z filtrem ACL | Planned | MVP · IDX-02, ING-04 |
| IDX-04 | RRF w kodzie (k=60, wagi 1/1) → top 30; pozycje z obu list w trace'ie | Planned | MVP · IDX-03 (D-49) |
| IDX-05 | Drex Max: `noul` na każdego kandydata w jednym wywołaniu Decisions API; próg P(tak) = 0,75 (D-77), max 30 | Planned | MVP · IDX-04 (D-47, D-48, D-50) |
| IDX-06 | Cohere `rerank-5-fast` na wszystkich kandydatach, którzy przeszli Drex Max | Planned | MVP · IDX-05 (D-45, D-50) |
| IDX-07 | Obiekt śladu etapów: lista kandydatów (ID, rank, score, P) po każdym etapie, zwracana w trybie debug i zapisywana w trace'ie | Planned | MVP · IDX-04 |
| IDX-08 | Budżety czasu i fallbacki: bez Drex Max → Cohere na top 30; bez Cohere → kolejność Drex Max/RRF; oznaczenie w trace'ie | Planned | MVP · IDX-06 |

### API — odpowiedź i API / R-M3, R-M5

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| API-01 | `POST /search` (SSE: fragmenty po kolejnych etapach) + `trace_id`; OpenAPI jako kontrakt | Planned | MVP · IDX-06 (D-13) |
| API-02 | `POST /answer` (SSE: najpierw cytowane fragmenty, potem tokeny) — `google/gemini-3.8-flash`, cytaty [n] + lista źródeł, jawne „nie wiem” | Planned | MVP · API-01 (D-26, D-28) |
| API-08 | „Nie wiem” bez LLM: brak kandydatów po Drex Max albo niski score Cohere; próg na case'ach `must_abstain` | Planned | MVP · API-02 (Q-25) |
| API-09 | Historia rozmowy: zapis rozmów w SQLite, pole `history` (ostatnie 5 tur) i przepisanie pytania na samodzielne | Planned | MVP · API-02 (D-75, D-92) |
| API-10 | Kontekst LLM: sekcja-rodzic znalezionych chunków (small-to-big), bez sąsiadów; warianty ±1 sąsiad i cały krótki dokument w benchmarku | Planned | MVP · API-02 (D-102) |
| API-03 | API indeksowania wg `docs/ingest-api.md`: `POST/PUT /v1/documents` (wiele plików, `target`, `external_id`), katalog, chunki, ślad ingestu, kosz/przywrócenie/purge, joby + SSE, `Idempotency-Key` | Planned | MVP · ING-08, ING-09, ING-10 (D-60) |
| API-04 | Egzekwowanie sesji i kluczy API na wszystkich endpointach | Planned | MVP (sesje) / P1 (klucze) · AUTH-02 |
| API-05 | Serwer MCP (`search`, `answer`) po Streamable HTTP ze streamingiem | Planned | P1 · API-02, AUTH-06 (D-13) |
| API-06 | `POST /v1/records`: indeksowanie danych bez pliku (rekordy `external_id`, `title`, `text`, `metadata`), upsert po `external_id` | Planned | P1 · API-03 (D-60) |
| API-07 | Testy kontraktu API indeksowania: paczka z błędnym plikiem, ta sama nazwa → nowa wersja, ten sam hash → `unchanged`, kosz → brak w wyszukiwaniu | Planned | MVP · API-03 |

### UI — frontend / R-M3

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| UI-01 | Logowanie i zmiana własnego hasła | Planned | MVP · AUTH-02 (D-11) |
| UI-02 | Upload wielu PDF naraz (przeciągnij i upuść), wybór miejsca: mój katalog / grupa (jedna lub kilka), status każdego pliku, akcja „Zastąp nową wersją” | Planned | MVP · API-03, ING-09 (D-56, D-59) |
| UI-03 | Playground: pytanie → strumieniowana odpowiedź z cytatami + **lejek etapów** (BM25, kNN, RRF, Drex Max z P(tak), Cohere) z pozycjami i score'ami | Planned | MVP · API-02, IDX-07 |
| UI-04 | Panel admina: użytkownicy i reset haseł (MVP); grupy i klucze API (P1) | Planned | MVP/P1 · AUTH-03, AUTH-05 |
| UI-05 | Kciuk 👍/👎 i „dodaj do golden setu” w playgroundzie; link do trace'u w Langfuse | Planned | MVP · UI-03, QA-01 |
| UI-06 | Widok ostatniego werdyktu benchmarku (lejek per etap, case'y z regresją) | Planned | P1 · QA-08 |
| UI-07 | Katalog: moje dokumenty i dokumenty moich grup (admin: wszystkie); status, wersja, chunki, data; usuwanie z potwierdzeniem do kosza, zakładka „Kosz” z przywracaniem | Planned | MVP · API-03, ING-10 (D-54, D-61) |
| UI-08 | Podgląd dokumentu: kroki ingestu, lista chunków (strona, sekcja, typ, tokeny, lematy), podświetlenie chunka w Markdown z Docling, historia wersji | Planned | MVP · ING-08, UI-07 (D-53) |
| UI-09 | Czat Raggera jak ChatGPT: lista rozmów, powrót i usuwanie, odpowiedzi strumieniowane z cytatami, lejek etapów dla każdej odpowiedzi | Planned | MVP · API-09 (D-92) |
| UI-10 | UI chunkowania: strategie dokumentu obok siebie, statystyki, wyniki benchmarku; wybór profilu głównego | Planned | MVP · ING-07, UI-08 (D-101) |
| UI-11 | Rozmowa głosowa w UI Raggera: własna implementacja (ElevenLabs STT/TTS, przerywanie) | Planned | P1 · UI-09 (D-90, D-103) |

### QA — jakość i ewaluacja / R-M4

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| QA-01 | Langfuse Cloud: logujemy wszystko — trace per zapytanie i rozmowę, span per etap z kandydatami, czasem, kosztem i wersjami promptów | Planned | MVP · IDX-07 (D-31, D-35, D-76) |
| QA-02 | Prompty w Langfuse (`answer`, `drex_noul`, sędziowie): pobieranie po etykiecie, cache, fallback z repo | Planned | MVP · QA-01 (D-32, D-40) |
| QA-03 | Format golden case (`expected_evidence` po dokumencie, stronie i cytacie, `expected_facts`, `reference_answer`, `must_abstain`, `query_class`, `kind`) + walidator | Done | 2026-11-29: `bench/` (`ragger-bench validate`), D-105–D-107 |
| QA-04 | Golden set: LLM generuje ~150 kandydatów ze stron zebranych dokumentów → weryfikacja w lokalnym widoku przeglądu (D-109) → cel 80–100 w `bench/golden/golden-v1.yaml` | In progress | MVP · narzędzia gotowe; czeka na extract (Docling), zgodę na płatny przebieg `generate` i dokumenty innych banków (QA-20) |
| QA-05 | Dopasowanie dowodu do fragmentu (dokument + strona + znormalizowany cytat) | Planned | MVP · QA-03 |
| QA-06 | `ragger bench`: ślad dowodu na każdym etapie (`hit_*`, `rank_*`, `p_drex`, `hit_context`, `cited`) + lejek | Planned | MVP · QA-05, IDX-07 |
| QA-07 | Metryki deterministyczne per etap: hit@1/5/10, recall@k, MRR, nDCG@10, precyzja filtra Drex Max, latencja, koszt | Planned | MVP · QA-06 |
| QA-08 | Werdykt per etap vs baseline z `main` (tolerancje, ≥3 case'y dobrze→źle) i raport z listą case'ów | Planned | MVP · QA-07 (D-38) |
| QA-09 | RAGAS + DeepEval: metryki kontekstowe na każdej liście kandydatów i metryki odpowiedzi; pełny przebieg ręcznie lub nocą | Planned | MVP · QA-06 |
| QA-10 | Sync golden setu: repo → dataset Langfuse; każdy przebieg = eksperyment z nazwą konfiguracji | Planned | MVP · QA-01, QA-03 |
| QA-11 | Kalibracja sędziów LLM na 20 ręcznie ocenionych case'ach | Planned | MVP · QA-09 |
| QA-12 | Promptfoo: provider HTTP Raggera, prompty `langfuse://`, asercje faktów i cytatów | Planned | P1 · QA-02, QA-10 |
| QA-13 | Ocena online: LLM-sędzia na ~10% prawdziwych zapytań, score w Langfuse | Planned | P1 · QA-01, QA-11 |
| QA-14 | Kolejki adnotacji: odpowiedzi z 👎, rozbieżni sędziowie, kandydaci do golden setu | Planned | MVP · UI-05, QA-01 |
| QA-15 | Dashboard Langfuse: latencja i koszt per etap, fallbacki, rozkład P(tak), odsetek „nie wiem” | Planned | P1 · QA-01 |
| QA-16 | Porównanie wariantów w benchmarku: 5 modeli decyzyjnych, bez filtra, `rerank-5-pro`, `text-embedding-3-large`, parametry RRF | Planned | P1 · QA-08 (D-46, D-48) |
| QA-17 | Bramka w CI: podzbiór ~20 case'ów, metryki deterministyczne | Planned | P1 · QA-08, SH-06 |
| QA-18 | Eksperyment: Basal lokalnie vs Drex Max | Planned | P1 · QA-16 (D-43) |
| QA-19 | Golden set a zmiany dokumentów: przy usunięciu lub nowej wersji sprawdzenie `expected_evidence` (cytat nadal na stronie?) i oznaczenie case'ów do przeglądu | Planned | MVP · QA-05, ING-09 (D-55, D-56) |
| QA-20 | Zebranie dokumentów do pierwszego golden setu | In progress | MVP · PKO: 119 PDF / 660 stron w `dane/` (sha256 zweryfikowane); brakuje 2–4 innych banków do pytań porównawczych (D-94, Q-45) |

### RT — router zapytań / R-M3 (bramka MVP), R-M6 (decomposition P1)

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| RT-01 | Klasyfikacja Drex Max `choice` na 4 klasy: retrieve, decompose, clarify, refuse (chitchat = refuse); reguły dla oczywistości | Planned | MVP · IDX-05 (D-91) |
| RT-02 | Bramka: retrieve → pipeline; clarify → LLM grzecznie pyta, w czym pomóc; refuse → przyjazny komunikat o zakresie; decompose w MVP jak retrieve | Planned | MVP · RT-01 (D-91) |
| RT-03 | Trafność routera w benchmarku na `query_class` z golden setu | Planned | MVP · RT-01, QA-06 |
| RT-04 | Decomposition: LLM rozbija na maks. 3 podpytania, każde przez pełny pipeline (z własną klasą), odpowiedź w sekcjach, „nie wiem”/odmowa per część | Planned | P1 · RT-03 (Q-24) |
| RT-07 | (Pomysł, P2) Sugestia zakresu: Drex Max `choice` nad grupami i katalogami użytkownika → podpowiedź „szukaj w…” | Planned | P2 · RT-03 (D-73) |

### AG — warstwa agentowa / R-M6

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| AG-01 | Przepisanie zapytania (mowa → tekst, liczby słownie, parafrazy) | Planned | P1 · QA-08 (D-15) |
| AG-02 | Pętla „szukaj → oceń wystarczalność (Drex Max `noul`) → doprecyzuj”, maks. 3 kroki | Planned | P1 · AG-01 |
| AG-03 | Weryfikacja ugruntowania odpowiedzi (Drex Max `noul` per zdanie) | Planned | P1 · API-02 |
| AG-04 | (P2) Graf encji i powiązań między dokumentami + wizualizacja w UI; ocena na pytaniach wieloskokowych | Planned | P2 · QA-16 (D-57) |

### OPS — utrzymanie / R-M5

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| OPS-01 | Sentry: błędy serwisu i niedostępność OpenRoutera/Qdranta; test braku treści zapytań i dokumentów w eventach | Planned | MVP · SH-05 (D-42) |
| OPS-02 | Snapshoty kolekcji Qdrant i aliasy do podmiany bez przestoju | Planned | P1 · IDX-01 |
| OPS-03 | Re-benchmark przed zmianą modelu lub promptu na `production` | Planned | P1 · QA-08 |
| OPS-04 | Cykl utrzymania: `agent-toolkit update/check`, `implementation-review`, archiwizacja zmian | Planned | SH-01 |

## Komentarze

Najprościej: `python scripts/roadmap_server.py` i przycisk „+ komentarz” na karcie. Ręcznie: dopisuj komentarze do zadań poniżej, jeden na linię, w formacie
`- **ID-ZADANIA** (data, autor): treść`. Tablica pokaże je na karcie zadania.

- **SH-03** (2026-11-28, Filip): nie mam żadnego projektu - budujemy od nowa Raggera
- **QA-20** (2026-11-28, Filip): Dokumenty do pierwszego golden setu właściciel zaraz ogarnie (typ dokumentów jeszcze nieustalony, Q-45). Po dostarczeniu: ingest do grupy, generacja kandydatów (QA-04), weryfikacja.
- **QA-04** (2026-11-29, Claude): Narzędzia `bench/` gotowe: validate, import, extract, generate, review, promote. Korpus PKO zaimportowany do `bench/corpus/manifest.yaml`. Pytania `comparison` wymagają drugiego banku.
