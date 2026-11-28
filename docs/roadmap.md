# Ragger — roadmap

Kanoniczne źródło planu (agent-toolkit `planning-boards`). Tablica
`docs/roadmap-kanban.html` to widok pochodny: najpierw zmieniaj ten plik, potem
uruchom `python scripts/render_roadmap_kanban.py`.

Cel: **Ragger to samodzielny serwis RAG, który po prostu działa.** Dostaje
dokumenty, a na pytanie zwraca właściwe fragmenty z cytatami, szybko i z
mierzalną jakością. Ma trzy tryby:

- `search`: szybka ścieżka do bota głosowego, hybrid search + rerank, p95 < 800 ms.
- `agentic-search`: dla trudnych pytań. Przepisanie i rozbicie pytania,
  ekstrakcja filtrów, wielokrokowe wyszukiwanie z oceną, czy zebrane dowody
  wystarczą.
- `answer`: odpowiedź oparta na dowodach z cytatami albo jawne „nie wiem”.

Pierwszym klientem jest SimplyBot (bankowy voicebot), korpusem startowym TOiP
polskich banków i FAQ. Ragger nie zna jednak domeny bankowej na sztywno.

Statusy: `Planned` · `Ready` · `In progress` · `Blocked` · `Done`.
Ścieżki: `SH` wspólne · `ING` ingestion · `IDX` indeks i hybrid search ·
`AG` warstwa agentowa · `API` API/MCP · `AUTH` konta i uprawnienia · `UI` frontend · `QA` jakość, eksperymenty, routing · `BEN` benchmark · `OPS` utrzymanie.

## Architektura docelowa (do potwierdzenia w R-SH-04)

```
 dokumenty (PDF/DOCX/HTML/MD)
      │  ING: Docling → struktura → chunking po sekcjach, tabele w całości,
      │       nagłówek kontekstowy chunka, metadane, wersja dokumentu
      ▼
 Qdrant: named vectors  dense (wielojęzyczny)  +  sparse (BM25 / bge-m3 sparse)
      │  IDX: Query API prefetch dense ‖ sparse → fuzja RRF → filtr payload
      ▼
 reranker (cross-encoder wielojęzyczny)  →  top_k fragmentów z cytatami
      ▲
      │  AG: analiza pytania → plan → [wyszukaj → oceń wystarczalność]×≤3 → dowody
      │
 API: /search  /agentic-search  /answer  /ingest  /collections   +  serwer MCP
      ▲
 BEN: Rag_benchmark (adapter HTTP) + golden set → bramka regresji w CI
```

## Kamienie milowe

| ID | Kamień milowy | Status | Zależności |
|---|---|---|---|
| R-M0 | Fundament: repo, agent-toolkit, uv, CI, compose z Qdrant | In progress | — |
| R-M1 | Ingestion i korpus startowy | Planned | R-M0 |
| R-M2 | Hybrid search + rerank + `/search` (kontrakt dla SimplyBot) | Planned | R-M1 |
| R-M3 | Golden set i benchmark w pętli | Planned | R-M2 |
| R-M4 | Warstwa agentowa (`/agentic-search`, `/answer`) | Planned | R-M2 |
| R-M5 | MCP, observability, hardening | Planned | R-M2 |

## Zadania

### SH — wspólne / R-M0

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| SH-01 | Repo `~/dev/Ragger` + agent-toolkit `init/install/setup/check` (backend) | Done | 2026-11-28; `check: clean` |
| SH-02 | Zbudować indeks Graft (`npx -y @nanonets/graft build`) | Blocked | Wymaga uruchomienia przez właściciela |
| SH-03 | Wcześniejsze podejście do RAG właściciela (inny komputer): przegląd i wnioski | Blocked | Czeka na właściciela |
| SH-04 | `problem-framing` + ADR: stack (uv, FastAPI, qdrant-client), modele, budżet latencji | Ready | — |
| SH-05 | Szkielet: uv, Python 3.12, src layout, ruff/mypy/pytest, pydantic-settings | Planned | SH-04 |
| SH-06 | CI: rozszerzyć Gitleaks o lint/format/type/test | Planned | SH-05 |
| SH-07 | `docker-compose`: Qdrant (przypięta wersja, wolumen) + Ragger | Planned | SH-05 |
| SH-08 | `docs/testing-strategy.md` (`test-strategy`) z abuse case: injection w dokumentach | Planned | SH-04 |
| SH-09 | Diagram Archify `docs/architecture/overview.*` | Done | 2026-11-28, wersja wstępna; aktualizować po decyzjach |

### ING — ingestion / R-M1

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| ING-01 | Korpus startowy: TOiP z Rag_benchmark (`toip_banks`) + FAQ/regulaminy fikcyjnego banku | Planned | SH-05 |
| ING-02 | Parser: Docling → Markdown z zachowaniem nagłówków i tabel; fallback pdfplumber | Planned | SH-05 |
| ING-03 | Chunking po strukturze: sekcje, tabele jako całość (wiersz + nagłówek kolumn), limit tokenów | Planned | ING-02 |
| ING-04 | Kontekstowy nagłówek chunka (tytuł › sekcja › podsekcja); opcjonalnie streszczenie LLM (contextual retrieval) | Planned | ING-03 |
| ING-05 | Metadane: źródło, strona, bank/wydawca, segment, typ dokumentu, data obowiązywania, hash | Planned | ING-03 |
| ING-06 | Idempotentny re-ingest: deduplikacja po hashu, wersje dokumentów, usuwanie nieaktualnych | Planned | ING-05 |
| ING-07 | Sanityzacja treści: dokument nigdy nie wydaje instrukcji modelowi (oznaczanie jako dane) | Planned | ING-03 |

### IDX — indeks i hybrid search / R-M2

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| IDX-01 | Kolekcja Qdrant z named vectors `dense` + `sparse` i indeksami payload pod filtry | Planned | SH-07 |
| IDX-02 | Dense: `baai/bge-m3` przez OpenRouter na start; `text-embedding-3-large` jako wariant w benchmarku | Planned | IDX-01 (D-46) |
| IDX-03 | Sparse: BM25 (Qdrant/fastembed, IDF modifier) lub bge-m3 sparse; obsługa polskiej fleksji | Planned | IDX-01 |
| IDX-04 | Query API: prefetch dense i sparse → fuzja RRF (porównać z DBSF) | Planned | IDX-02, IDX-03 |
| IDX-05 | Reranker `cohere/rerank-5-fast` przez `/api/v1/rerank`; `retrieve_k` → `top_k`; warianty: `rerank-5-pro`, Jev `noul` | Planned | IDX-04 (D-45) |
| IDX-06 | Dobór hiperparametrów z benchmarku (chunk size, k, wagi fuzji, próg score) | Planned | BEN-03 |
| IDX-07 | Cache embeddingów zapytań + timeouty; degradacja do samego sparse przy awarii embeddera | Planned | IDX-04 |

### AG — warstwa agentowa / R-M4

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| AG-01 | Analiza pytania: przepisanie (mowa → tekst, liczby słownie), rozbicie na podpytania | Planned | IDX-05 |
| AG-02 | Ekstrakcja filtrów z pytania (np. bank, segment, produkt) → filtr Qdrant | Planned | AG-01, ING-05 |
| AG-03 | Pętla: wyszukaj → oceń wystarczalność dowodów → doprecyzuj zapytanie; limit kroków i czasu | Planned | AG-01 |
| AG-04 | Router trybów: kiedy wystarczy szybki `search`, a kiedy agentic (koszt i latencja) | Planned | AG-03 |
| AG-05 | `answer`: odpowiedź tylko z dowodów, cytaty `[źródło, strona]`, jawne „nie wiem” | Planned | AG-03 |
| AG-06 | Weryfikacja ugruntowania (każde zdanie odpowiedzi ma pokrycie w dowodach) | Planned | AG-05 |
| AG-07 | (opcj.) HyDE jako narzędzie agenta, a nie domyślna ścieżka | Planned | AG-03, BEN-03 |

### API — API i MCP / R-M2, R-M5

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| API-01 | `POST /search`: fragmenty + cytaty + score + `trace_id`, wersja zwykła i streaming SSE (fragmenty po kolejnych etapach); OpenAPI jako kontrakt dla SimplyBot | Planned | IDX-05 (D-13) |
| API-02 | `POST /ingest`, `GET/DELETE /collections`, `GET /documents` | Planned | ING-06 |
| API-03 | `POST /answer` ze streamingiem SSE: najpierw cytowane fragmenty, potem tokeny odpowiedzi; później `POST /agentic-search` | Planned | AG-05 (D-13) |
| API-04 | Egzekwowanie klucza API i sesji użytkownika na wszystkich endpointach | Planned | API-01, AUTH-05 |
| API-05 | Serwer MCP (`search`, `answer`) po Streamable HTTP ze streamingiem postępu; auth kluczem API | Planned | API-03 (D-13) |
| API-06 | Kształt odpowiedzi pod narzędzie webhook ElevenLabs (krótki tekst + cytaty) | Planned | API-01 |

### BEN — benchmark / R-M3

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| BEN-01 | Naprawić Rag_benchmark: `qdrant_hybrid` robi tylko dense; `client.search` → `query_points` | Ready | — |
| BEN-02 | Golden set PL: ~150 pytań (opłaty, karty, logowanie) z oczekiwanym fragmentem i odpowiedzią | Planned | ING-01 |
| BEN-03 | Uruchamianie benchmarku na prawdziwym pipeline Raggera; forma do decyzji (Q-13) | Planned | API-01 (D-30) |
| BEN-04 | Macierz eksperymentów: chunking × embedder × dense/sparse/hybrid × reranker × agentic | Planned | BEN-02, BEN-03 |
| BEN-05 | Metryki: hit_rate@k, MRR, nDCG, context_recall, faithfulness, latency p95, koszt/zapytanie | Planned | BEN-04 |
| BEN-06 | Pytania „z mowy” (transkrypcje STT z błędami) jako osobny podzbiór | Planned | BEN-02 |
| BEN-07 | Bramka regresji w CI na małym podzbiorze (blokuje merge przy spadku) | Planned | BEN-05, SH-06 |
| BEN-08 | (opcj.) Qdrant vs pgvector na tym samym golden secie | Planned | BEN-04 |

### AUTH — konta, grupy, uprawnienia / R-M2

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| AUTH-01 | Schemat SQLite: users, groups, memberships, documents, api_keys, ingest_jobs; migracje | Planned | SH-05 (D-04) |
| AUTH-02 | Proste logowanie login + hasło (argon2, sesja w cookie); pierwszy admin z komendy CLI; zmiana własnego hasła | Planned | AUTH-01 (D-01) |
| AUTH-03 | Role admin / user; admin zakłada użytkowników i grupy, przypisuje członków, resetuje hasła | Planned | AUTH-02 (D-03, D-18) |
| AUTH-04 | ACL: dokument prywatny albo grupowy; filtr owner/group w każdym zapytaniu do Qdrant | Planned | AUTH-03, IDX-01 (D-02) |
| AUTH-05 | Klucze API per aplikacja przypisane do grup: tworzenie, rotacja, odwołanie, rate limit | Planned | AUTH-03 (D-12) |
| AUTH-06 | Testy: user nie widzi cudzych dokumentów przez search/answer/MCP ani przez klucz API | Planned | AUTH-04, AUTH-05 |

### UI — frontend testowy / R-M2

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| UI-01 | React + Vite + Tailwind: logowanie, zmiana własnego hasła | Planned | AUTH-02 (D-11) |
| UI-02 | Upload PDF + lista dokumentów ze statusem ingestu i widocznością (prywatny/grupa) | Planned | API-02 |
| UI-03 | Playground: pytanie → strumieniowana odpowiedź z cytatami + fragmenty ze score każdego etapu (BM25, kNN, RRF, rerank) | Planned | API-01, API-03 |
| UI-04 | Panel admina: użytkownicy (z resetem hasła), grupy, klucze API | Planned | AUTH-03, AUTH-05 |
| UI-05 | Ocena wyniku w playgroundzie (dobry/zły + oczekiwany fragment) → zasila golden set | Planned | UI-03, BEN-02 |

### QA — jakość, eksperymenty i routing / R-M3

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| QA-01 | Langfuse w docker-compose (profil `obs`) + klucze w `.env.example` | Planned | SH-07 (D-31, Q-14) |
| QA-02 | Trace per zapytanie: span na etap (router, BM25, kNN, RRF, filtr, rerank, answer) z czasami i score'ami | Planned | QA-01, API-01 |
| QA-03 | Prompty w Langfuse (`answer`, `router`, `rerank`, sędziowie): pobieranie po etykiecie, cache, fallback z repo | Planned | QA-01 (Q-20) |
| QA-04 | Format golden case (`expected_evidence` po dokumencie, stronie i cytacie, `expected_facts`, `must_abstain`) + walidator | Planned | SH-05 (Q-13) |
| QA-05 | Sync golden setu: repo → dataset Langfuse i testy promptfoo | Planned | QA-01, QA-04 |
| QA-06 | `ragger bench`: metryki per etap, baseline, werdykt poprawa / bez zmian / regresja, raport z listą zmienionych przypadków | Planned | QA-04, API-03 (Q-15) |
| QA-07 | Promptfoo: konfiguracja (provider HTTP Ragger, prompty `langfuse://`, asercje faktów i cytatów) | Planned | QA-03, QA-05 |
| QA-08 | Kalibracja sędziów LLM na 20 ręcznie ocenionych przypadkach | Planned | QA-06 |
| QA-09 | Bramka w CI: podzbiór ~20 przypadków przy PR | Planned | QA-06, SH-06 |
| QA-10 | Router zapytań: kaskada reguły → embeddingi → mały LLM; metryka trafności w benchmarku | Planned | IDX-04 (Q-16, Q-17, Q-18) |
| QA-11 | Pre-filter decyzyjny: `noul` na fragment przez OpenRouter Decisions API (start `nace-ai/drex-max`), 30 → 10 przed Cohere; porównanie 5 modeli decyzyjnych i wariantu bez filtra w benchmarku | Planned | IDX-04, IDX-05 (D-47, D-48) |
| QA-12 | Playground: link do trace'u, „dodaj do golden setu”, widok ostatniego werdyktu | Planned | UI-03, QA-06 |
| QA-13 | Ocena online: LLM-sędzia ocenia próbkę prawdziwych zapytań, score w Langfuse | Planned | QA-02, QA-08 (D-42) |
| QA-14 | Kciuk 👍/👎 w UI → score w Langfuse; 👎 trafia do kolejki kandydatów golden setu | Planned | UI-03, QA-02 (D-42) |
| QA-15 | (P1) Eksperyment: Basal lokalnie (basal-serve, MLX) vs Jev przez OpenRouter — trafność, latencja i obciążenie Maca | Planned | D-43 |

### OPS — utrzymanie / R-M5

| ID | Zadanie | Status | Zależności / uwagi |
|---|---|---|---|
| OPS-01 | Tracing per zapytanie: kroki agenta, użyte filtry, score, czasy (OpenTelemetry/Langfuse) | Planned | API-01 |
| OPS-02 | Sentry SDK + test braku treści zapytań i dokumentów w eventach | Planned | SH-05 |
| OPS-03 | Snapshoty i backup kolekcji Qdrant; aliasy kolekcji do podmiany bez przestoju | Planned | IDX-01 |
| OPS-04 | Cykl utrzymania: `agent-toolkit update/check`, `implementation-review`, re-benchmark przed zmianą modelu | Planned | SH-01 |

## Komentarze

Najprościej: `python scripts/roadmap_server.py` i przycisk „+ komentarz” na karcie. Ręcznie: dopisuj komentarze do zadań poniżej, jeden na linię, w formacie
`- **ID-ZADANIA** (data, autor): treść`. Tablica pokaże je na karcie zadania.

- **BEN-01** (2026-11-28, Claude): przykładowy komentarz — format działa, można usunąć.
- **SH-03** (2026-11-28, Filip): nie mam żadnego projektu - budujemy od nowa Raggera
