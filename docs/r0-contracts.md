# SH-13 — specyfikacja kontraktów R0

Status: kontrakt SH-13, specyfikacja zaakceptowana 2026-11-29.
Zakres autoryzowany zadaniem: wyłącznie modele, kontrakty i testy kontraktowe.
Nie dodajemy działających tras, workerów, klientów providerów ani wyszukiwania.

## Cel i źródła

Cursor i implementator indeksu muszą móc pracować niezależnie, bez zgadywania
nazw pól, reguł ACL, semantyki zdarzeń i zakończenia indeksowania.
Źródła: SH-13/R0 w `docs/roadmap.md`, ADR 0001, D-112–D-118,
`docs/api/search.openapi.yaml`, `docs/ingest-api.md`, `docs/testing-strategy.md`.
R0 ma jednego lokalnego właściciela, bez kont, kluczy API i telemetrii.

## Warianty

Wybrany do przeglądu: Pydantic + deklaratywny JSON konfiguracji Qdrant + DDL SQLite,
Protocol i fake testowy. Nie dodaje zależności runtime ani operacji sieciowych.
Alternatywa: SDK Qdrant i repozytoria SQLite już teraz — wykracza poza kontrakty.
Alternatywa: sam dokument — nie wykryje dryfu implementacji ani błędnych danych.

## Chunk i ACL

Moduł `backend/src/ragger/contracts/chunks.py`, Pydantic v2, extra=forbid.

| Pole | Typ / reguła |
|---|---|
| chunk_id | UUID, jednocześnie ID punktu Qdrant |
| doc_id | UUID, odwołanie do documents.doc_id |
| title | niepusty tytuł, bez ścieżki systemowej |
| page | int >= 1, numer PDF od 1 |
| page_end | int >= page albo null; null oznacza jedną stronę |
| section | niepusty string albo null, ścieżka nagłówków sekcji |
| path | title, gdy section=null; inaczej dokładnie title + ` › ` + section |
| kind | enum text/table |
| text | niepusty Markdown; tabela zachowuje nagłówki kolumn |
| content_hash | lowercase hex SHA-256 UTF-8 dokładnego text; brak normalizacji |
| owner_id | niepusty string, R0 zawsze `local` nadany przez serwer |
| group_ids | lista unikalnych niepustych stringów; R0 zawsze [] |

Wszystkie pola wymagane, również nullable; nie ma domyślnego publicznego ACL.
Hash treści nie jest globalnym ID: identyczne cytaty na różnych stronach zachowują
osobne chunk_id. ID jest stabilne przy ponowieniu tej samej paczki indeksowania;
wersjonowanie/re-ingest dokumentów to R5. Metadane i tekst są payloadem punktu.
Ingest wyznacza ID i metadane, indeks ich nie zmienia.

Dostęp do punktu: owner_id=principal.owner_id LUB przecięcie group_ids i grup
principala jest niepuste. Brak principala lub pól ACL oznacza brak dostępu.
scope.group_ids/doc_ids wyłącznie zawężają ten warunek, nigdy go nie zastępują.
W R0 principal jest serwerowy (`local`, []); klient nie ustawia owner_id.
Żądana obca grupa daje 403 przed uruchomieniem streamu. Od R3/R4 principalem jest
też sesja użytkownika i klucz API — pełna reguła i macierz odmów: `docs/acl.md`.

## Qdrant

Kolekcja `ragger_chunks_v1`; named vectors:
`dense: {size: 1024, distance: Cosine}` oraz
`sparse: {modifier: idf}` w sparse_vectors. Każdy punkt ma oba wektory.
Indeksy payload keyword: doc_id, owner_id, group_ids, content_hash; integer: page.
UUID serializujemy do stringów w payloadzie; ID punktu to UUID chunk_id.
Payload ma dokładnie pola chunka opisane wyżej. Brak indeksu pełnotekstowego.
BM25: indeks dostarcza wagi TF/normalizację długości po polskiej lematyzacji,
Qdrant nalicza IDF dokładnie raz. Wagi nie mogą już zawierać IDF.
Tokenizer, słownik sparse i parametry BM25 muszą być wspólne dla dokumentów
oraz zapytań; ich implementacja i utrwalenie to ING-04/IDX-01, poza SH-13.
Kontrakt nie podaje gotowych embeddingów ani implementacji BM25.

## SQLite — DDL, bez połączeń produkcyjnych

`backend/src/ragger/contracts/schema.sql`: PRAGMA foreign_keys=ON wymagane dla
każdego połączenia; tylko dwie tabele, bez users/groups/memberships.

- documents: doc_id TEXT PRIMARY KEY (UUID), filename TEXT NOT NULL (basename),
  title TEXT NOT NULL, content_hash TEXT NOT NULL (SHA-256 surowego PDF),
  owner_id TEXT NOT NULL, group_ids TEXT NOT NULL (JSON array),
  storage_key TEXT NOT NULL UNIQUE (klucz względny w wolumenie, bez `..`),
  created_at/updated_at TEXT NOT NULL (UTC RFC3339); `updated_at` zmienia się
  przy nowej wersji, przeniesieniu do kosza i przywróceniu dokumentu.
- ingest_jobs: job_id TEXT PRIMARY KEY (UUID), batch_id TEXT NOT NULL (UUID),
  doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE RESTRICT,
  status TEXT NOT NULL CHECK IN queued/parsing/chunking/indexing/completed/failed,
  chunks_count INTEGER NOT NULL DEFAULT 0 CHECK >=0,
  error_code TEXT nullable (kod techniczny, bez exception string),
  created_at/updated_at TEXT NOT NULL (UTC RFC3339).
- Indeksy: documents(owner_id), ingest_jobs(doc_id), ingest_jobs(batch_id),
  ingest_jobs(status). JSON group_ids walidowany jako lista stringów w modelu;
  DDL sprawdza poprawny JSON i typ array. Hash sprawdzany w DDL i modelu.
- failed wymaga error_code; pozostałe statusy wymagają null.
  Transakcja tworzy document i queued job razem; completed dopiero po sukcesie
  index_chunks. Uszkodzony PDF wykryty po przyjęciu => failed, nie znikający job.

## Granica ingest → indeks

`backend/src/ragger/contracts/index.py`:
`class ChunkIndexer(Protocol): async def index_chunks(self, chunks: Sequence[Chunk]) -> None`.
Przyjmuje surowy tekst i metadane, nie embeddingi. Adapter indeksu odpowiada za
lematyzację, BM25, embeddingi i upsert do Qdrant. Ingest nie importuje klientów
providerów. Pusta lista jest no-op. Sukces oznacza, że wszystkie punkty są
potwierdzone i widoczne w odczycie; nie tylko dodane do kolejki.
Błąd zgłasza IndexingError z bezpiecznym kodem index_unavailable lub
embedding_unavailable. Może pozostawić część punktów; retry tej samej paczki
upsertuje te same ID, bez duplikatów. R0 nie gwarantuje atomowości całego dokumentu;
failed job nie jest prezentowany jako ukończony. Batch nie może zawierać
powtórzonych chunk_id — błąd walidacji przed zapisem.
Fake w backend/tests/fakes.py przechowuje snapshoty po ID, obsługuje no-op,
upsert i wymuszony błąd; nie udaje ACL ani jakości Qdrant.

## API ingestu

Kanoniczny plik `docs/api/ingest.openapi.yaml`, OpenAPI 3.1; wspólne schematy
z search przez względne $ref. R0 security=[]; opisuje serwerowego principala.

- POST /v1/documents: multipart z wymaganym files[] (min 1), wiele PDF.
  Bez target/external_id/Idempotency-Key w R0. 202: batch_id, items w kolejności
  plików. Item queued: filename, status, doc_id, job_id; item rejected:
  filename, status, error {error, detail}; rozłączne oneOf. Błędny MIME/signatura
  => rejected, pozostałe pliki nadal queued; wszystkie rejected => też 202.
  Brak files[] => 422; błędny multipart => 400. Bez limitów rozmiaru (D-95).
  Nazwa pliku jest etykietą, nigdy ścieżką zapisu. Duplikaty i wersje to R5:
  w R0 każde przyjęcie tworzy nowy doc_id i job_id.
- GET /v1/jobs/{job_id}: 200 JobStatus; 404 dla brakującego lub niedostępnego joba.
  W kolejce: `queue_position` (1 = następny po zajętych slotach). `cancel_requested`
  po żądaniu anulowania.
- POST /v1/jobs/{job_id}/cancel: 200 JobStatus (queued → od razu failed/cancelled;
  trwający job → `cancel_requested` do granicy etapu); 409 gdy completed/failed.
- Kolejka ingestu: do 2 jobów równolegle (D-104), bez limitu głębokości FIFO.
- GET /v1/jobs/{job_id}/events: SSE `event: status`, data=JobStatus.
  Natychmiast bieżący snapshot, następnie zmiany. Terminal completed/failed
  wysyłany raz na połączenie, potem EOF. Ponowne połączenie zwraca aktualny
  snapshot (nie replay); brak Last-Event-ID. Heartbeat to komentarz SSE.
  Każdy snapshot: job_id, batch_id, doc_id, status, chunks_count, error_code,
  created_at, updated_at; opcjonalnie `trace` (ING-08: ukończone kroki parse/chunk/index
  z duration_ms, liczbami stron/tabel/chunków, ostrzeżeniami). Te same reguły co SQLite.
- GET /v1/documents/{doc_id}/chunks: 200 {doc_id, items: Chunk[], next_offset}.
  offset>=0 default 0, limit 1..200 default 100. Kolejność page, chunk_id.
  next_offset=null na końcu. Przed completed: 409 document_not_ready;
  niedostępny/brak dokumentu: 404. Nie zwraca wektorów ani ścieżki pliku.
- Błąd przed startem streamu używa HTTP+JSON; po rozpoczęciu `event: error`,
  data=Error i EOF, bez wycieku wewnętrznego wyjątku.

## Domknięcie search

Zachowujemy istniejące nazwy i przyszłe pola z search.openapi.yaml.
R0: query_class=retrieve, rewritten_query=null, message=null; abstain=true
wyłącznie przy pustych wynikach; brak routera/rerankingu nie jest awarią
(degraded nie zawiera drex_skipped/rerank_skipped tylko z powodu zakresu R0).
Domyślny Accept lub */* daje JSON; text/event-stream daje SSE, nieobsługiwany
Accept => 406. Search POST jest strumieniowany przez fetch, nie EventSource.

- StagePos ma wymagane rank (int>=1|null) i score (finite number|null):
  oba null dla braku na liście, oba obecne dla trafienia.
- Każdy Fragment ma stages.bm25/knn/rrf; score/rank końcowe w R0 równe rrf.
- SSE: stage bm25_knn, stage rrf, dokładnie jeden result (SearchResponse), EOF.
  stage ma stage, elapsed_ms>=0, candidates>=0. Nie zawiera fragmentów;
  wyniki cytowalne są w result. W razie niedostępnego embeddingu pusta lista
  kNN i degraded=[embedding_unavailable], BM25 i RRF nadal działają.
- RRF k=60, wagi 1/1, retrievery top50, RRF top30, top_k ogranicza wynik.
  Zdarzenie result ma identyczny payload co JSON; wszystkie zdarzenia są ramkami
  `event: ...\ndata: <JSON>\n\n`. Błąd po HTTP 200 => error + EOF, bez result.
- 403 forbidden_group + log bezpieczeństwa przed rozpoczęciem SSE. Log allowlist:
  event=forbidden_group, principal_kind=user|api_key|local, principal_id,
  requested_group_id, trace_id. Bez query, treści PDF, sekretów, nagłówków.
  W R0 principal_kind=local i principal_id=local. Nie ma implementacji logowania
  w SH-13, jedynie schema i wymaganie dla API-11.

## Akceptacja i ryzyka

Kontraktowe testy (bez sieci) muszą wykryć: brak ACL, złą stronę/hash/path,
nieznane pola, duplikaty ID, niewłaściwy status/terminalny błąd, niezgodne
wektory/payload, naruszenie FK/constraints SQLite, błędne multipart oneOf,
wiszące $ref, brak wymaganych pól stages i błędne przykłady SSE.
Modele JSON Schema porównujemy z komponentami OpenAPI; brak działających tras
oznacza brak porównania app.openapi() dla tych endpointów do czasu API-11/ING-01.
Testy nie mogą uznawać fake za dowód izolacji ACL.

| Ryzyko R0 | Wpływ / prawdopodobieństwo | Wymagany dowód |
|---|---|---|
| Obce dokumenty w search/chunks/jobach | wysoki / średnie | kontrakt fail-closed teraz; prawdziwy Qdrant i API abuse w AUTH-04/API-11/ING-01 |
| Completed mimo niepełnego indeksowania | średni / średnie | kontrakt błędu/retry; integracja workera w ING-01 |
| Utrata joba/dokumentu lub rozjechane ID | wysoki / niskie | SQLite constraints/FK teraz; test trwałości ING-01/SH-11 |
| UI nie kończy streamu albo myli ranki | średni / wysokie | kontrakty przykładów SSE/stages teraz; integracja API i UI w API-11/UI-12 |
| PDF spoza formatu psuje całą paczkę | średni / średnie | kontrakt mixed batch teraz; prawdziwy upload w ING-01 |
| Sekret/treść zapytania w logu odmowy | wysoki / niskie | zamknięty model logu teraz; przechwycone wyjścia w QA-24/API-11 |

Źródła ocen: SH-13, AUTH-04, ING-01, API-11, UI-12 i D-115/D-116.
Oceny nie obniżają istniejącej głębokości; nowe oceny wymagają korekty/potwierdzenia
właściciela przed użyciem ich do obniżenia testów. Brak testu runtime nie jest PASS.

## Granice zmiany i handoff

Docelowo tylko backend/contracts, backend/tests, docs API/kontrakty/ryzyka,
roadmapa i kontekst tej zmiany. Nie zmieniamy ingestu, frontendu ani konfiguracji
uruchomienia. Diagram `docs/architecture/overview.html` (zastąpił r0-target) pozostaje źródłem architektury; plan
sprawdzi potrzebę dopisania granicy kontraktu przy użyciu Archify.
Po zatwierdzeniu specyfikacji: pisemny plan, plan-review, TDD, testy i lint/type/build,
niezależny implementation-review, commit i push wyłącznie feat/r0-search oraz
sprawdzenie GitHub Actions. Zero płatnych wywołań API.

Implementacja Python używa immutable tuple dla Chunk.group_ids; na drucie JSON jest to array.
DDL i qdrant.json są deklaracjami, nie automatyczną migracją/provisioningiem.

## Implementacja IDX-01 / AUTH-04 (2026-11-29)

Adapter `ragger.qdrant.QdrantIndex` realizuje provisioning deklaracji JSON oraz
Protocol `ChunkIndexer` bez zmiany jego sygnatury. Gotowe wektory wstrzykuje async
`VectorProvider` (`Sequence[Chunk] -> Mapping[UUID, ChunkVectors]`). Providerów
embedding/BM25 nie ma do IDX-02/ING-04. Centralny `acl_filter(Principal, Scope)`
obowiązuje dense i sparse; brak principala odrzuca operację. Szczegóły integracji,
obsługi błędów i uruchamiania prawdziwych testów Qdrant: `docs/development.md`.
