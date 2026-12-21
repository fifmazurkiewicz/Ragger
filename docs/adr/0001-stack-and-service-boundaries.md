# ADR 0001 — Stack, granice serwisu, budżet latencji, kontrakt `/search`

- Status: **Zaakceptowana** (2026-11-29, Q-49 → D-112); budżet latencji Q-47 → D-111; RRF D-113, SSE od R0 D-114, 403 + log D-115
- Roadmapa: SH-04; SH-05, SH-07, SH-08 zrealizował ragger-codex (zgodność niżej); API-11 (R0), API-01 (R3)
- Źródła: `docs/vision.md` (D-02, D-04, D-09, D-12, D-13, D-16, D-17, D-27, D-44–D-50,
  D-71, D-75, D-77, D-80), `docs/quality-vision.md`, `docs/ingest-api.md`

## Kontekst

Ragger to lokalna pokazówka (D-17): jeden użytkownik-właściciel, serwisy na
localhost, wszystkie modele przez OpenRouter (D-44). Pierwszy zewnętrzny klient to
SimplyBot — voicebot, który używa Raggera jak wyszukiwarki (`/search`, D-71, D-75).
Domyślny stack z agent-toolkit (Vercel/Render/Supabase) **nie obowiązuje**:
projekt dokumentuje uruchomienie lokalne przez docker-compose (D-16) i SQLite (D-04).

## Decyzja

### Stack

| Warstwa | Wybór | Decyzja |
|---|---|---|
| Backend | Python 3.12, FastAPI, uv, src layout, ruff + mypy + pytest | D-27, SH-05 |
| Frontend | React + Vite + Tailwind | D-11 |
| Metadane | SQLite (users, groups, documents, jobs, api_keys, conversations) | D-04 |
| Wektory | Qdrant, named vectors `dense` (bge-m3, 1024) + `sparse` (BM25 na lematach spaCy) | D-09, D-22, D-46 |
| Ingest | Docling bez OCR, kolejka w procesie + tabela jobów, 2 joby równolegle | D-23, D-24, D-99 |
| Modele | OpenRouter: embeddingi, decider Decisions API (Gemini Decisions domyślnie od D-132; Drex Max opt-in), Cohere rerank, Gemini 3.8 Flash | D-44–D-48, D-132 |
| Obserwowalność | Langfuse Cloud (trace per zapytanie), Sentry dla błędów (OPS-01) | D-35, D-42 |
| Uruchomienie | docker-compose: qdrant + backend + frontend; dev bez Dockera dla backendu/frontendu | D-16, SH-07 |
| Benchmark | `bench/` (`ragger-bench`), później `ragger bench` w backendzie | D-105 |

### Granice serwisu

```
             ┌──────────────── Ragger (localhost) ────────────────┐
UI (React) ──┤ sesja cookie                                        │
SimplyBot ───┤ Authorization: Bearer → grupy klucza (D-12 / API-04) │
MCP (P1) ────┤                                                      │
             │  /v1/search  /v1/answer  /v1/documents  /v1/jobs     │
             │  router → BM25‖kNN → RRF → Drex Max → Cohere → (LLM) │
             │  SQLite  ·  Qdrant  ·  pliki PDF (wolumen)           │
             └───────────────┬──────────────────────────────────────┘
                             │ HTTPS: OpenRouter, Langfuse Cloud, Sentry
```

- **Ragger odpowiada za:** dokumenty, uprawnienia (ACL egzekwowane w filtrze
  Qdrant, D-02; kanonicznie `docs/acl.md`), wyszukiwanie, odpowiedź z cytatami
  (także `style: voice`, F3), historię rozmów w swoim UI; pełne STT/TTS UI
  (ElevenLabs) pozostaje UI-11 Planned.
- **Poza Raggerem:** intencje bankowe, dialog i TTS/STT SimplyBota (SimplyBot ma
  własny router, D-34); Ragger nie zna klientów banku ani ich danych.
- **SimplyBot → Ragger:** `POST /v1/search` i `POST /v1/answer` (w tym
  `style: "voice"`), kluczem API (`Authorization: Bearer`) przypisanym do grup.
  Ragger nie woła SimplyBota. Kontrakt głosu: `docs/api/voice-channel.md`.
- **Wersjonowanie:** wszystkie ścieżki API produktu pod `/v1` (spójnie z `docs/ingest-api.md`);
  wyjątek operacyjny: `GET /health` (liveness procesu, bez prefiksu).
  Zmiana niekompatybilna = `/v2`; nowe pola opcjonalne nie łamią `/v1`.

### Budżet latencji `/v1/search` (D-111: p95 ≤ 2 s)

Cel dla SimplyBota (decyzja właściciela, Q-47): **p95 ≤ 2 s** do pełnej listy
fragmentów (lokalnie, ciepły proces); p50 zmierzymy w Langfuse. Budżet per etap i
zachowanie po przekroczeniu:

| Etap | Budżet p95 | Po przekroczeniu |
|---|---|---|
| Router (reguły + Drex Max `choice`) | 300 ms | `retrieve` (D-65) |
| Embedding zapytania (bge-m3) | 250 ms | tylko BM25, flaga `degraded` |
| Qdrant: BM25 ‖ kNN batch | 100 ms | błąd 503 (bez tego nie ma wyniku) |
| RRF w kodzie | 5 ms | — |
| Drex Max `noul` × 30 | 900 ms | pomijamy filtr, Cohere na top 30 (quality-vision §1) |
| Cohere `rerank-5-fast` | 400 ms | kolejność Drex Max albo RRF |
| Narzut (ACL, serializacja, Langfuse async) | 50 ms | Langfuse nigdy nie blokuje odpowiedzi |

Suma ścieżki krytycznej (router ‖ embedding) ≈ 1,75 s, zapas ok. 0,25 s.
SimplyBot przy dłuższych zapytaniach gra „chwileczkę” (D-111).
Router i embedding startują równolegle. Każdy fallback trafia do trace'u i do
pola `degraded` odpowiedzi. `/v1/answer`: czas do pierwszego tokenu p95 ≤ 2,5 s.
Tura głosowa `/v1/answer` (`style=voice`, F3) ma twardy budżet całej tury
`ANSWER_VOICE_BUDGET_S` (domyślnie 6 s) → `degraded: answer_timeout`; kontrakt w
[`docs/api/voice-channel.md`](../api/voice-channel.md).

### Kontrakt `/v1/search`

Kanoniczny kontrakt: [`docs/api/search.openapi.yaml`](../api/search.openapi.yaml).
FastAPI generuje OpenAPI z modeli; test kontraktu (API-01) porównuje wygenerowany
schemat z tym plikiem, więc zmiana bez aktualizacji dokumentu nie przejdzie CI.

- `Accept: text/event-stream` → zdarzenia `stage` (po każdym etapie) i `result`
  **od R0** (D-13, D-114); `Accept: application/json` → jedna odpowiedź jako drugi tryb.
- RRF liczony w kodzie (D-49, D-113): jedno zapytanie batch do Qdrant zwraca osobne
  listy BM25 i kNN, fuzja w Pythonie; każdy fragment ma `stages.bm25`, `stages.knn` i
  `stages.rrf` (pozycja i score) w odpowiedzi i w trace'ie.
- Odpowiedź zawsze ma `trace_id` (Langfuse), `query_class`, listę `results` z
  `doc_id`, `title`, `page`, `text`, `score`, `rank` i `stages` (pozycje per etap),
  `abstain` (`true`, gdy nikt nie przeszedł Drex Max, D-80) i `degraded`.
- Zakres: domyślnie wszystkie grupy klucza/użytkownika; `scope.group_ids` tylko
  zawęża (D-72). Grupa spoza uprawnień → 403, nie ciche pominięcie, plus log
  bezpieczeństwa: id klucza albo użytkownika i żądana grupa, bez treści zapytania (D-115).

## Konsekwencje

- (+) SH-05 ma jednoznaczny układ; SimplyBot może zacząć integrację na makiecie
  kontraktu przed gotowym pipeline'em.
- (+) Budżet wyznacza timeouty klientów OpenRouter i warunki fallbacków.
- (−) Nawet 2 s może wymusić pominięcie Drex Max na wolnym łączu; benchmark
  pokaże koszt jakości (QA-16).
- (−) Kontrakt pod `/v1` oznacza dyscyplinę wersjonowania od pierwszego dnia.

## Rozważone alternatywy

- **Qdrant RRF w Query API** — odrzucone (D-49): brak pozycji per lista w trace'ie.
- **Postgres zamiast SQLite** — później, przy wielu instancjach (D-04).
- **Domyślny stack toolkitu (Vercel/Render/Supabase)** — sprzeczne z D-16/D-17.

## Zgodność implementacji

Skeleton `feat/skeleton` (8219623) jest implementacją zgodną z tym ADR; lista
rozbieżności (bez przepisywania) w `.agent/context/changes/sh-04-adr/research.md`.
Roadmapa: przyrosty R0–R7 (D-110) — `/v1/search` roboczy w R0 (API-11), stabilny
kontrakt dla SimplyBota w R3 (API-01).
