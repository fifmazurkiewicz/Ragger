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

Zasada MVP (koordynator, 2026-11-29): cienkie pionowe przyrosty — każdy uruchamialny end-to-end i prowadzący do wersji docelowej, bez prac poziomych na zapas. Zastępują dawne R-M0…R-M6; ID zadań bez zmian.

| ID | Kamień milowy | Status | Zależności |
|---|---|---|---|
| R0 | Walking skeleton: upload PDF → Docling → chunki → Qdrant → `/v1/search` (BM25 ‖ kNN → RRF) → fragmenty w UI; `ragger-bench` mierzy hit@k/recall na golden v1 | In progress | — |
| R1 | Rerank: Drex Max + Cohere z fallbackami; ślad dowodu per etap (lejek) i werdykt vs baseline w bench | Planned | R0 |
| R2 | Odpowiedź LLM z cytatami albo „nie wiem” + Langfuse + Sentry | Planned | R1 |
| R3 | Kontrakt `/v1/search` dla SimplyBota: stabilne OpenAPI + SSE + klucz API przypisany do grupy (SimplyBot S4 zależy od R3) | Planned | R1 |
| R4 | Konta i grupy: logowanie, admin, grupy i członkostwo w UI | Planned | R3 |
| R5 | Dokumenty jako produkt: API indeksowania, katalog, wersje, kosz, ślad ingestu, profile chunkowania | Planned | R4 |
| R6 | Czat, router, agentic, MCP, głos | Planned | R2, R4 |
| R7 | Jakość pogłębiona i kolejne banki: RAGAS/DeepEval, Langfuse datasets, Promptfoo, bramka CI, porównania między bankami | Planned | R2 |

## Czeka na właściciela

Jedno miejsce na sprawy, których agent nie rozstrzyga. Decyzje z opcjami są też w
`docs/open-questions.md` (kolumna Decisions na tablicy).

| Sprawa | Gdzie | Co odblokowuje |
|---|---|---|
| Akceptacja ADR 0001 i kontraktu `/v1/search` (szkic OpenAPI) | Q-49 · `docs/adr/0001-stack-and-service-boundaries.md` | SH-04 Done, API-11 (R0), API-01 (R3) |
| Oceny ryzyk (wpływ, prawdopodobieństwo) w strategii testów | Q-50 · `docs/testing-strategy.md` | SH-10 Done, obniżanie głębokości testów |
| Przegląd 150 kandydatów (roboczy golden-v1 = pierwszych 100, D-118); cel 80–100 zaakceptowanych | `cd bench && uv run ragger-bench review` → http://127.0.0.1:8767 | zweryfikowany golden-v1 → QA-22 |
| Specyfikacja UX frontendu (szkic) i decyzje Q-51…Q-57 | `docs/ux/frontend-spec.md` · Q-51…Q-57 | UI-14…UI-24, zakres podglądu „pod spodem” i kont w UI |
| Akceptacja diagramów | `docs/architecture/overview.html`, `query-pipeline.html`, `golden-set.html` | — |

## Podział pracy (R0–R3)

Zatwierdzony przez właściciela 2026-11-29. Wykonawca jest przy każdym zadaniu jako `👤 claude|codex|cursor`.
Każdy pracuje na własnym branchu w worktree ukrytym w repo (`.worktrees/<agent>`, ignorowane przez git — decyzja właściciela: jeden folder projektu), w rozłącznych katalogach; review krzyżowe wg agent-toolkit
(codex → claude, claude → codex, codex → cursor). Claude prowadzi: kontrakty (SH-13), scalanie, E2E, bench, roadmapa.

| Agent | Obszar | Katalogi | Branch R0 / worktree |
|---|---|---|---|
| claude | ingest, jakość/bench, kontrakty, dokumentacja, integracja | `backend/…/ingest`, `bench/`, `docs/` | `feat/r0-ingest` (główny checkout `~/dev/Ragger`) |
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
| SH-04 | `problem-framing` + ADR: stack, granice serwisu, budżet latencji, kontrakt API | In progress | R0 · ADR 0001 + `docs/api/search.openapi.yaml` (szkice); budżet rozstrzygnięty (D-111: p95 ≤ 2 s); **czeka na akceptację właściciela (Q-49)**; rozbieżności ze skeletonem → SH-11, SH-12 albo zamknięte (`sh-04-adr/research.md`) |
| SH-05 | Szkielet monorepo: `backend/` (uv, Python 3.12, FastAPI, src layout, ruff/mypy/pytest) + `frontend/` (React + Vite + Tailwind) | Done | 2026-11-29: ragger-codex, `feat/skeleton` 8219623 (FastAPI `/health`, React/Vite/Tailwind); scalone do `feat/golden-set-v1` |
| SH-06 | CI: Gitleaks + lint/format/type/test dla backendu i frontendu; diagnoza: GitHub nie tworzy żadnych runów (0 runów, brak check suite github-actions) — do sprawdzenia billing/blokada Actions na koncie | In progress | 👤 claude · R0 · repo publiczne od 2026-11-29 (gitleaks na całej historii czysty), więc blokada Actions powinna zniknąć; Done po zielonym CI na PR `feat/golden-set-v1` → `main` |
| SH-07 | `docker-compose`: Qdrant (przypięta wersja, wolumen, dashboard tylko na localhost:6333) + backend + frontend | Done | 2026-11-29: ragger-codex; Qdrant v1.16.3, wolumen, porty na 127.0.0.1; `docker compose up` jeszcze niesprawdzony |
| SH-08 | `.env.example`: `OPENROUTER_API_KEY`, `LANGFUSE_*`, `SENTRY_DSN`; bez sekretów w repo | Done | 2026-11-29: unia zmiennych obu gałęzi (OPENROUTER, LANGFUSE_*, SENTRY_DSN, QDRANT_URL, BACKEND_URL) |
| SH-09 | Diagram Archify `docs/architecture/overview.*` | Done | 2026-11-28; aktualizowany po decyzjach |
| SH-10 | `docs/testing-strategy.md` (`test-strategy`): ryzyka, abuse case (cudze dokumenty, injection w PDF) | In progress | 2026-11-29: draft `docs/testing-strategy.md`; oceny ryzyk czekają na właściciela |
| SH-11 | Compose: trwały wolumen `ragger_data` dla PDF-ów i SQLite backendu (rozbieżność ADR #2) | Planned | 👤 claude · R0 · przed ING-01 (ADR 0001) |
| SH-13 | Krok 0 R0 — kontrakty przed pracą równoległą: schemat chunka i metadanych, kolekcja Qdrant (named vectors, payload, ACL), SQLite (`documents`, `ingest_jobs`), granica `index_chunks(chunks)`, OpenAPI endpointów ingestu (upload, status joba SSE, lista chunków) i `/v1/search`; ryzyka R0 w `testing-strategy.md` | Planned | 👤 claude · R0 · SH-04; odblokowuje pracę codexa i cursora |
| SH-12 | Sprawdzić `docker compose up --build` całego stosu przez OrbStack (Qdrant już działa: 127.0.0.1:6333, v1.16.3) (rozbieżność ADR #7) | Planned | 👤 codex · R0 · SH-07 |
| ING-01 | Upload wielu PDF w jednej paczce + kolejka w procesie + job per plik + postęp przez SSE | Planned | 👤 claude · R0 · SH-05, SH-11; w R0 minimalne SQLite: `documents`, `ingest_jobs` (bez użytkowników) (D-05, D-23) |
| ING-02 | Docling → Markdown z nagłówkami i tabelami, bez OCR (OCR jako wariant benchmarku) | Planned | 👤 claude · MVP · ING-01 (D-24) |
| ING-03 | Chunking strukturalny: sekcje, tabele w całości (duże wierszami z nagłówkami kolumn), ścieżka „dokument › sekcja” w chunku | Planned | 👤 claude · MVP · ING-02 (D-06) |
| ING-04 | Lematyzacja spaCy (PL) dla BM25: tekst chunków i zapytania | Planned | 👤 codex · MVP · ING-03 (D-22) |
| ING-05 | Metadane chunka: dokument, strona, sekcja, typ (tabela/tekst), hash; idempotentny re-ingest i usuwanie | Planned | 👤 claude · MVP · ING-03 |
| ING-06 | Treść dokumentów zawsze jako dane, nie instrukcje (ochrona przed injection) | Planned | 👤 claude · MVP · ING-03 |
| IDX-01 | Kolekcja Qdrant: named vectors `dense` (1024) + `sparse` (BM25, modyfikator IDF), indeksy payload (ACL, dokument) | Planned | 👤 codex · MVP · SH-07 |
| IDX-02 | Embeddingi `baai/bge-m3` przez OpenRouter (ingest i zapytania), cache embeddingów zapytań | Planned | 👤 codex · MVP · IDX-01 (D-46) |
| IDX-03 | Zapytanie batch: BM25 top 50 i kNN top 50 z filtrem ACL | Planned | 👤 codex · MVP · IDX-02, ING-04 |
| IDX-04 | RRF w kodzie (k=60, wagi 1/1) → top 30; pozycje z obu list w trace'ie | Planned | 👤 codex · MVP · IDX-03 (D-49) |
| IDX-07 | Obiekt śladu etapów: lista kandydatów (ID, rank, score, P) po każdym etapie, zwracana w trybie debug i zapisywana w trace'ie | Planned | 👤 codex · MVP · IDX-04 |
| AUTH-04 | Pole ACL (`owner_id`, `group_ids`) w każdym punkcie Qdrant i filtr w każdym zapytaniu od pierwszego dnia | Planned | 👤 codex · R0 · IDX-01; w R0 jeden lokalny właściciel, pole i filtr od pierwszego dnia (D-02) |
| API-11 | `POST /v1/search` roboczy: JSON, BM25 ‖ kNN → RRF, `include_stages`, bez klucza (localhost); pola wg szkicu OpenAPI | Planned | 👤 codex · R0 · IDX-04 |
| UI-12 | Widok R0: upload PDF, status ingestu, lista chunków dokumentu, pytanie → lista fragmentów z pozycjami BM25/kNN/RRF | Planned | 👤 cursor · R0 · ING-01, API-11; proxy Vite dziś tylko `/health` — dodać `/v1` |
| QA-03 | Format golden case (`expected_evidence` po dokumencie, stronie i cytacie, `expected_facts`, `reference_answer`, `must_abstain`, `query_class`, `kind`) + walidator | Done | 2026-11-29: `bench/` (`ragger-bench validate`), D-105–D-107 |
| QA-04 | Golden set: LLM generuje ~150 kandydatów ze stron zebranych dokumentów → weryfikacja w lokalnym widoku przeglądu (D-109) → cel 80–100 w `bench/golden/golden-v1.yaml` | In progress | 👤 claude · R0 · 2026-11-29: 150 kandydatów (48 wywołań, $0.3727, budżet < 1 USD); golden-v1 ROBOCZY = pierwszych 100 (`status: draft`, `review_status: pending`, D-118); czeka na przegląd właściciela (`ragger-bench review`, http://127.0.0.1:8767) |
| QA-05 | Dopasowanie dowodu do fragmentu (dokument + strona + znormalizowany cytat) | Planned | 👤 claude · MVP · QA-03 |
| QA-20 | Zebranie dokumentów do pierwszego golden setu | Done | 2026-11-29: golden v1 = tylko PKO BP — 119 PDF / 660 stron w `dane/PKOBP/` (sha256 OK, D-98) |
| QA-23 | Ekstrakcja Docling korpusu PKO → `bench/corpus/pages/` | Done | 2026-11-29: 119/119 dokumentów, 660 stron (241 z tabelami, 11 prawie pustych → kandydaci na OCR); Docling 2.154.0 |
| QA-22 | `ragger-bench run`: golden v1 przez `/v1/search` → hit@1/5/10 i recall@k dla BM25, kNN i RRF; raport w repo | Planned | 👤 claude · R0 · QA-04, QA-05, API-11 |
| UI-14 | Podział `App.tsx` na features, `api/http.ts` z `ApiError`, `AbortController` na zapytaniach, współdzielony mock API (dev + testy) zgodny z OpenAPI | Planned | 👤 cursor · R0 · P1 · UI-12; spec: `docs/ux/frontend-spec.md` §7–8 |
| UI-15 | Klient SSE (fetch + stream, parser, `Last-Event-ID`, backoff, fallback na polling): postęp ingestu i etapy wyszukiwania | Planned | 👤 cursor · R0 · P1 · UI-14, SH-13, Q-56 |
| UI-16 | Shell i nawigacja docelowa (Szukaj, Dokumenty, Jakość, Admin), baner trybu lokalnego, pasek stanu usług | Planned | 👤 cursor · R0 · P1 · UI-12 |

### R1 — przyrost / R1

Gotowe, gdy: To samo zapytanie przechodzi przez Drex Max i Cohere, a bench pokazuje, na którym etapie ginie dowód.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| IDX-05 | Drex Max: `noul` na każdego kandydata w jednym wywołaniu Decisions API; próg P(tak) = 0,75 (D-77), max 30 | Planned | 👤 codex · MVP · IDX-04 (D-47, D-48, D-50) |
| IDX-06 | Cohere `rerank-5-fast` na wszystkich kandydatach, którzy przeszli Drex Max | Planned | 👤 codex · MVP · IDX-05 (D-45, D-50) |
| IDX-08 | Budżety czasu i fallbacki: bez Drex Max → Cohere na top 30; bez Cohere → kolejność Drex Max/RRF; oznaczenie w trace'ie | Planned | 👤 codex · MVP · IDX-06 |
| QA-06 | `ragger bench`: ślad dowodu na każdym etapie (`hit_*`, `rank_*`, `p_drex`, `hit_context`, `cited`) + lejek | Planned | 👤 claude · MVP · QA-05, IDX-07 |
| QA-07 | Metryki deterministyczne per etap: hit@1/5/10, recall@k, MRR, nDCG@10, precyzja filtra Drex Max, latencja, koszt | Planned | 👤 claude · MVP · QA-06 |
| UI-13 | Lejek etapów w UI wyszukiwania: kto odpadł na Drex Max (P(tak)), pozycja po Cohere, fallbacki | Planned | 👤 cursor · R1 · IDX-07, IDX-06 |
| QA-08 | Werdykt per etap vs baseline z `main` (tolerancje, ≥3 case'y dobrze→źle) i raport z listą case'ów | Planned | 👤 claude · MVP · QA-07 (D-38) |
| UI-17 | Podgląd „pod spodem” w 3 poziomach: „Jak to znaleziono”, tryb diagnostyczny, znacznik `degraded`, „nie wiem” vs błąd usługi, „Diagnozuj: czemu nie znalazło” | Planned | 👤 cursor · R1 · P1 · UI-13, UI-15, Q-52, Q-56 |

### R2 — przyrost / R2

Gotowe, gdy: Pytanie w UI daje strumieniowaną odpowiedź z cytatami albo „nie wiem”, a trace jest w Langfuse.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| API-02 | `POST /answer` (SSE: najpierw cytowane fragmenty, potem tokeny) — `google/gemini-3.8-flash`, cytaty [n] + lista źródeł, jawne „nie wiem” | Planned | 👤 claude · MVP · API-01 (D-26, D-28) |
| API-08 | „Nie wiem” bez LLM: brak kandydatów po Drex Max albo niski score Cohere; próg na case'ach `must_abstain` | Planned | 👤 claude · MVP · API-02 (Q-25) |
| API-10 | Kontekst LLM: sekcja-rodzic znalezionych chunków (small-to-big), bez sąsiadów; warianty ±1 sąsiad i cały krótki dokument w benchmarku | Planned | 👤 claude · MVP · API-02 (D-102) |
| QA-01 | Langfuse Cloud: logujemy wszystko — trace per zapytanie i rozmowę, span per etap z kandydatami, czasem, kosztem i wersjami promptów | Planned | 👤 codex · MVP · IDX-07 (D-31, D-35, D-76) |
| QA-02 | Prompty w Langfuse (`answer`, `drex_noul`, sędziowie): pobieranie po etykiecie, cache, fallback z repo | Planned | 👤 claude · MVP · QA-01 (D-32, D-40) |
| UI-03 | Playground: pytanie → strumieniowana odpowiedź z cytatami + **lejek etapów** (BM25, kNN, RRF, Drex Max z P(tak), Cohere) z pozycjami i score'ami | Planned | 👤 cursor · MVP · API-02, IDX-07 |
| UI-05 | Kciuk 👍/👎 i „dodaj do golden setu” w playgroundzie; link do trace'u w Langfuse | Planned | 👤 cursor · MVP · UI-03, QA-01 |
| OPS-01 | Sentry: błędy serwisu i niedostępność OpenRoutera/Qdranta; test braku treści zapytań i dokumentów w eventach | Planned | 👤 codex · MVP · SH-05 (D-42) |
| UI-24 | CI frontendu: smoke dostępności (axe) i raport rozmiaru bundla | Planned | 👤 cursor · R2 · P2 · SH-06, Q-51 |

### R3 — przyrost / R3

Gotowe, gdy: SimplyBot z kluczem API dostaje fragmenty tylko ze swojej grupy, a test kontraktu pilnuje OpenAPI.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| API-01 | `POST /search` (SSE: fragmenty po kolejnych etapach) + `trace_id`; OpenAPI jako kontrakt | Planned | 👤 codex · R3 · API-11, AUTH-06; stabilny kontrakt `docs/api/search.openapi.yaml` + SSE + test kontraktu (D-13) |
| AUTH-01 | Schemat SQLite: users, groups, memberships, documents, ingest_jobs, api_keys; migracje | Planned | 👤 claude · R3 · w R3: `api_keys` + grupy; users/memberships w R4 (D-04) |
| AUTH-06 | Klucze API per aplikacja przypisane do grup, zakresy `read`/`write`; rotacja, odwołanie, rate limit | Planned | 👤 codex · R3 · AUTH-01; grupy zakładane z CLI, UI w R4 (D-12) |
| API-04 | Egzekwowanie sesji i kluczy API na wszystkich endpointach | Planned | 👤 codex · R3 (klucze) / R4 (sesje) · AUTH-06 |
| AUTH-07 | Testy: user nie widzi cudzych dokumentów przez search, answer, MCP ani klucz API | Planned | 👤 claude · R3 (klucze, ACL) / R4 (sesje) · AUTH-04, AUTH-06 |

### R4 — przyrost / R4

Gotowe, gdy: Dwóch użytkowników widzi tylko swoje dokumenty i dokumenty swoich grup.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| AUTH-02 | Logowanie login + hasło (argon2, sesja w cookie); pierwszy admin z CLI; zmiana własnego hasła | Planned | MVP · AUTH-01 (D-01) |
| AUTH-03 | Admin: zakładanie użytkowników i reset haseł | Planned | MVP · AUTH-02 (D-18) |
| AUTH-05 | Grupy: admin zakłada i przypisuje członków; członek wrzuca dokumenty do swoich grup | Planned | P1 · AUTH-03 (D-03, D-29) |
| UI-01 | Logowanie i zmiana własnego hasła | Planned | MVP · AUTH-02 (D-11) |
| UI-04 | Panel admina: użytkownicy i reset haseł (MVP); grupy i klucze API (P1) | Planned | MVP/P1 · AUTH-03, AUTH-05 |
| UI-18 | Stany sesji i uprawnień: 401/403/404/429, wygaśnięcie sesji z zachowanym pytaniem, ekran „brak dostępu” | Planned | 👤 cursor · R4 · P1 · UI-01, Q-53 |
| UI-19 | Widoczność podglądu „pod spodem” per rola (admin/członek/klucz), link do Langfuse wg decyzji | Planned | 👤 cursor · R4 · P1 · UI-17, UI-18, Q-52 |
| UI-20 | Ekran startowy z checklistą pierwszego uruchomienia, wymuszona zmiana hasła, komponent `SecretOnce` (hasło tymczasowe, klucz API) | Planned | 👤 cursor · R4 · P2 · UI-01, UI-04 |
| UI-21 | Wybór zakresu („Scope”: grupy/katalogi) obok pytania (D-72) | Planned | 👤 cursor · R4 · P2 · UI-03, AUTH-05 |

### R5 — przyrost / R5

Gotowe, gdy: Nowa wersja dokumentu podmienia chunki bez przestoju, a usunięty dokument znika z wyszukiwania.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| API-03 | API indeksowania wg `docs/ingest-api.md`: `POST/PUT /v1/documents` (wiele plików, `target`, `external_id`), katalog, chunki, ślad ingestu, kosz/przywrócenie/purge, joby + SSE, `Idempotency-Key` | Planned | MVP · ING-08, ING-09, ING-10 (D-60) |
| API-06 | `POST /v1/records`: indeksowanie danych bez pliku (rekordy `external_id`, `title`, `text`, `metadata`), upsert po `external_id` | Planned | P1 · API-03 (D-60) |
| API-07 | Testy kontraktu API indeksowania: paczka z błędnym plikiem, ta sama nazwa → nowa wersja, ten sam hash → `unchanged`, kosz → brak w wyszukiwaniu | Planned | MVP · API-03 |
| ING-07 | Profile chunkowania: struktura+small-to-big (aktywny domyślny), stały rozmiar, contextual retrieval LLM; warianty do porównania tworzone na żądanie w osobnych kolekcjach | Planned | MVP · ING-03 (D-88, D-101) |
| ING-08 | Ślad kroków ingestu per job: etap, czas, liczby (strony, tabele, chunki, tokeny), ostrzeżenia (strony bez tekstu → sugestia OCR), koszt embeddingów | Planned | MVP · ING-05 (D-53) |
| ING-09 | Wersje dokumentu: stabilne `doc_id`, wykrycie tej samej nazwy w tym samym miejscu, hash → no-op, ingest obok + atomowa podmiana chunków, historia wersji | Planned | MVP · ING-05 (D-56) |
| ING-10 | Kosz: `deleted_at` + wykluczenie z wyszukiwania, przywracanie bez ingestu, sprzątanie po 30 dniach (plik, metadane, chunki); testy na brak osieroconych chunków | Planned | MVP · ING-05 (D-55, D-61) |
| ING-11 | Kolejka ingestu bez limitów: 2 joby równolegle, postęp, anulowanie joba | Planned | MVP · ING-01 (D-95, D-104) |
| UI-02 | Upload wielu PDF naraz (przeciągnij i upuść), wybór miejsca: mój katalog / grupa (jedna lub kilka), status każdego pliku, akcja „Zastąp nową wersją” | Planned | MVP · API-03, ING-09 (D-56, D-59) |
| UI-07 | Katalog: moje dokumenty i dokumenty moich grup (admin: wszystkie); status, wersja, chunki, data; usuwanie z potwierdzeniem do kosza, zakładka „Kosz” z przywracaniem | Planned | MVP · API-03, ING-10 (D-54, D-61) |
| UI-08 | Podgląd dokumentu: kroki ingestu, lista chunków (strona, sekcja, typ, tokeny, lematy), podświetlenie chunka w Markdown z Docling, historia wersji | Planned | MVP · ING-08, UI-07 (D-53) |
| UI-10 | UI chunkowania: strategie dokumentu obok siebie, statystyki, wyniki benchmarku; wybór profilu głównego | Planned | MVP · ING-07, UI-08 (D-101) |
| QA-19 | Golden set a zmiany dokumentów: przy usunięciu lub nowej wersji sprawdzenie `expected_evidence` (cytat nadal na stronie?) i oznaczenie case'ów do przeglądu | Planned | MVP · QA-05, ING-09 (D-55, D-56) |
| OPS-02 | Snapshoty kolekcji Qdrant i aliasy do podmiany bez przestoju | Planned | P1 · IDX-01 |
| UI-22 | Bezpieczny render treści z PDF: sanityzacja Markdown, CSP i nagłówki, test XSS | Planned | 👤 cursor · R5 · P1 · UI-08 |
| UI-23 | Wirtualizacja listy chunków i code-splitting tras | Planned | 👤 cursor · R5 · P2 · UI-08, Q-51 |

### R6 — przyrost / R6

Gotowe, gdy: Rozmowa z historią w UI, router odmawia pytań spoza zakresu, MCP odpowiada w kliencie.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| API-09 | Historia rozmowy: zapis rozmów w SQLite, pole `history` (ostatnie 5 tur) i przepisanie pytania na samodzielne | Planned | MVP · API-02 (D-75, D-92) |
| UI-09 | Czat Raggera jak ChatGPT: lista rozmów, powrót i usuwanie, odpowiedzi strumieniowane z cytatami, lejek etapów dla każdej odpowiedzi | Planned | MVP · API-09 (D-92) |
| RT-01 | Klasyfikacja Drex Max `choice` na 4 klasy: retrieve, decompose, clarify, refuse (chitchat = refuse); reguły dla oczywistości | Planned | MVP · IDX-05 (D-91) |
| RT-02 | Bramka: retrieve → pipeline; clarify → LLM grzecznie pyta, w czym pomóc; refuse → przyjazny komunikat o zakresie; decompose w MVP jak retrieve | Planned | MVP · RT-01 (D-91) |
| RT-03 | Trafność routera w benchmarku na `query_class` z golden setu | Planned | MVP · RT-01, QA-06 |
| RT-04 | Decomposition: LLM rozbija na maks. 3 podpytania, każde przez pełny pipeline (z własną klasą), odpowiedź w sekcjach, „nie wiem”/odmowa per część | Planned | P1 · RT-03 (Q-24) |
| RT-07 | (Pomysł, P2) Sugestia zakresu: Drex Max `choice` nad grupami i katalogami użytkownika → podpowiedź „szukaj w…” | Planned | P2 · RT-03 (D-73) |
| AG-01 | Przepisanie zapytania (mowa → tekst, liczby słownie, parafrazy) | Planned | P1 · QA-08 (D-15) |
| AG-02 | Pętla „szukaj → oceń wystarczalność (Drex Max `noul`) → doprecyzuj”, maks. 3 kroki | Planned | P1 · AG-01 |
| AG-03 | Weryfikacja ugruntowania odpowiedzi (Drex Max `noul` per zdanie) | Planned | P1 · API-02 |
| AG-04 | (P2) Graf encji i powiązań między dokumentami + wizualizacja w UI; ocena na pytaniach wieloskokowych | Planned | P2 · QA-16 (D-57) |
| API-05 | Serwer MCP (`search`, `answer`) po Streamable HTTP ze streamingiem | Planned | P1 · API-02, AUTH-06 (D-13) |
| UI-11 | Rozmowa głosowa w UI Raggera: własna implementacja (ElevenLabs STT/TTS, przerywanie) | Planned | P1 · UI-09 (D-90, D-103) |

### R7 — przyrost / R7

Gotowe, gdy: Werdykt nocnego benchmarku z sędziami LLM i pytaniami porównawczymi na golden v2.

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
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
| QA-21 | Pytania porównawcze między bankami (`kind: comparison`): drugi bank w `dane/<Bank>/`, import, generacja, golden v2 | Planned | R7 · drugi bank (D-98) |
| UI-06 | Widok ostatniego werdyktu benchmarku (lejek per etap, case'y z regresją) | Planned | P1 · QA-08 |
| OPS-03 | Re-benchmark przed zmianą modelu lub promptu na `production` | Planned | P1 · QA-08 |
| OPS-04 | Cykl utrzymania: `agent-toolkit update/check`, `implementation-review`, archiwizacja zmian | Planned | SH-01 |

## Komentarze

Najprościej: `python scripts/roadmap_server.py` i przycisk „+ komentarz” na karcie. Ręcznie: dopisuj komentarze do zadań poniżej, jeden na linię, w formacie
`- **ID-ZADANIA** (data, autor): treść`. Tablica pokaże je na karcie zadania.

- **SH-03** (2026-11-28, Filip): nie mam żadnego projektu - budujemy od nowa Raggera
- **QA-20** (2026-11-28, Filip): Dokumenty do pierwszego golden setu właściciel zaraz ogarnie (typ dokumentów jeszcze nieustalony, Q-45). Po dostarczeniu: ingest do grupy, generacja kandydatów (QA-04), weryfikacja.
- **QA-04** (2026-11-29, Claude): Narzędzia `bench/` gotowe: validate, import, extract, generate, review, promote. Korpus PKO zaimportowany do `bench/corpus/manifest.yaml`. Pytania `comparison` wymagają drugiego banku.
