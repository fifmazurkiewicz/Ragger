# QA-01 — Langfuse Cloud (trace per job ingestu + interfejs etapów search)

Status: implementacja + testy + review (drugi przebieg, nie niezależny) gotowe; draft PR → main.
Zaakceptowane przez koordynatora: specyfikacja i plan poniżej (bez bramki właściciela).
Graft: MCP nie połączył się; orientacja przez `rg` i lekturę kodu ingestu.
Źródła: `docs/vision.md` D-31, D-35, D-76; `docs/quality-vision.md` sekcja 5.

## Plan i decyzje

- Bez nowej zależności: klient to ~100 linii stdlib (`urllib`) do `POST /api/public/ingestion`
  (Basic auth, batch zdarzeń `trace-create`/`span-create`/`generation-create`). SDK Langfuse
  wymagałby zmiany locka, a potrzebujemy tylko wysyłki zdarzeń. Ryzyko: format zdarzeń nie był
  zweryfikowany względem żywej usługi (zero prawdziwych wysyłek) — do sprawdzenia przy pierwszym
  połączeniu z kluczami właściciela (OPS/QA-15).
- `ragger.observability`: `Tracer` → `Trace` → `Span`; `EventSink` to wymienny klient (fake w testach).
  Bez obu `LANGFUSE_*` tracer jest wyłączony (brak wątku, brak sieci).
- Wysyłka: kolejka ograniczona (1000), jeden wątek daemon, timeout 5 s, przy pełnej kolejce zdarzenia
  są odrzucane (licznik `dropped`) — wywołujący nigdy nie czeka. Błędy logowane samą klasą wyjątku,
  nigdy kluczem ani nagłówkiem. Każde wywołanie Tracer jest osłonięte `try/except`.
- Ingest: trace `ingest.job` per job; spany `parsing` (strony, tabele), `chunking`, `indexing`
  (liczba chunków), czasy `duration_ms`, wynik końcowy (status, `error_code`, `chunks_count`);
  koszt embeddingów jako `generation-create` (model, tokeny, `costDetails`), gdy indeksator wystawia
  `last_embedding_usage: EmbeddingUsage` (dzisiejszy `MemoryChunkIndexer` nie embeduje — brak zdarzenia).
- Prywatność ingestu (AGENTS.md): tylko metadane techniczne — id, liczby, czasy, kody błędów, nazwa klasy
  wyjątku. Bez nazw plików, ścieżek, tekstu dokumentów i komunikatów wyjątków (test).
- Interfejs search dla codexa (IDX-07, bez edycji kodu search): `tracer.trace("search", trace_id=…, groups=…)`,
  `with trace.stage(Stage.RRF, k=60) as s: s.candidates([Candidate(chunk_id, rank, score, p)])`;
  `trace.trace_id` do odpowiedzi API; `trace.embedding(...)`, `trace.end(...)`. Etapy: bm25, knn, rrf,
  drex_max, cohere_rerank, llm_answer; lista kandydatów ucięta do 100. Tracer jest w `app.state.ragger.tracer`.
  D-120 (2026-11-29): właściciel zatwierdził pełną treść pytań i fragmentów. Jawny parametr
  `input` trafia na top-level trace; `/v1/search` JSON/SSE zapisuje pytanie i output wyników,
  zachowując trace ID odpowiedzi. Błędy mają stabilny kod bez komunikatu wyjątku.
- Zamykanie: `lifespan` wywołuje `tracer.close()` (flush ≤5 s) po zatrzymaniu workera.

## Scenariusze ryzyka (oceny do potwierdzenia przez właściciela)

| Scenariusz | Wpływ | Prawdop. | Test |
|---|---|---|---|
| Awaria/wolny Langfuse psuje albo zawiesza ingest (utrata pracy użytkownika) | wysoki | średnie | sink rzucający wyjątek: job `completed`; pełna kolejka nie blokuje; zablokowana sieć |
| Klucze Langfuse lub treść dokumentów/ścieżki wyciekają do logów lub zdarzeń (abuse/prywatność) | wysoki | niskie | brak kluczy i nagłówka Basic w logach; brak nazwy pliku, ścieżki, komunikatu błędu w zdarzeniach |
| Telemetria włączona przypadkiem bez konfiguracji | średni | niskie | brak kluczy / tylko jeden klucz → klient nie powstaje |
| Ślad etapów nieczytelny dla IDX-07 (zły kontrakt) | średni | średnie | stage span: nazwa, kandydaci (id, rank, score, P), błąd bez komunikatu, cap 100 |
| Koszt embeddingów niewidoczny | niski | średnie | generation z tokenami i kosztem |

## Weryfikacja

```text
backend: ruff check, ruff format --check, mypy src — czyste; pytest — 55 passed, 4 skipped
(13 nowych w tests/test_observability.py; sieć zablokowana autouse, zero prawdziwych wysyłek)
```

## implementation-review (drugi przebieg, nie niezależny)

Sprawdzone: kolejność flush (marker po zdarzeniach, wysyłka przed `set`); `close()` ogranicza
oczekiwanie; wyjątek w spanie nie jest połykany (`__exit__` zwraca None); `Trace.end` idempotentne;
brak wycieku przez `metadata` ingestu. Bez znalezisk blokujących.

## Otwarte kwestie

- Format zdarzeń `usageDetails`/`costDetails` i endpoint zweryfikować na żywej usłudze po dodaniu kluczy
  (zgoda na wysyłkę testową od właściciela).
- Indeksator z embeddingami (Qdrant/OpenRouter) ma ustawiać `last_embedding_usage` — to część IDX.
- Trace input/output `/v1/search` i zgodność SSE `trace_id` wdrożone w D-120.
- `/v1/answer` nie istnieje jeszcze; pełne D-120 pozostaje kryterium odbioru R2.
- Szczegóły aktualnej weryfikacji: `../qa-01-d120/evidence.md`; 128 passed, 4 skipped, 19 deselected, mypy/lint/format/build clean.
- Scores, datasety, prompty (QA-02, QA-10…) poza zakresem.
- Właściciel potwierdza oceny ryzyka z tabeli.
