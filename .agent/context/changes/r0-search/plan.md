# R0 search — plan implementacji

Cel: IDX-03/04/07 i API-11 wg docs/api/search.openapi.yaml oraz D-113–116.
Plan i specyfikacja: zaakceptowane przez koordynatora.

Architektura: istniejący QdrantIndex jako jedyna granica odczytu ACL; SearchPipeline wykonuje BM25 i embedding/kNN równolegle, następnie czysty RRF. API konsumuje wspólny iterator etapów dla JSON i SSE. Principal z serwera przez zależność, domyślnie local (bez grup); ciało nie przyjmuje tożsamości. Debug opt-in przez parametr debug, bez zmiany domyślnego payloadu. Brak Langfuse w R0 — ślad w obiekcie odpowiedzi debug, integracja QA-01 osobno.

Etapy (każdy: test red → implementacja → green → progress → commit → push → CI):
1. Krok 0: cherry-pick .gitleaks.toml, statusy poprzedniego zadania po weryfikacji CI.
2. Krok 1: qdrant.py odrzuca różnego owner przed embeddingiem/upsert; BM25 UUID w SQLite i markerze Qdrant bez ACL, odmowa przy niezgodności/utracie słownika. Testy test_qdrant.py i test_indexing.py: odmowa i nietknięty oryginał, utrata/wymiana słownika. Brak adopcji starej niepustej kolekcji bez markera — reindex z backupu.
3. IDX-03: search.py retrieval, to_thread dla spaCy/SQLite, obie query limit50 z ACL; fallback tylko embedding_unavailable, błędy Qdrant są terminalne. Testy real Qdrant z >50 obcymi punktami.
4. IDX-04: deterministyczny RRF sum(1/(60+rank)), top30, remisy chunk_id; test literalnego oracle i ograniczeń.
5. IDX-07: ślad ID/rank/score/P(null) dla bm25, knn, rrf, czasy; bez tekstu w śladzie. Test debug i brak trace domyślnie.
6. API-11: router search_api.py i modele contracts/search.py; JSON domyślny, Accept SSE, 406; stage bm25_knn, stage rrf, jeden result/EOF, error po200; 403 i SecurityLog; top_k1..30/history<=5; testy API rzeczywisty Qdrant + QA24 helper importowany z zatwierdzonej gałęzi. Docs, diagram Archify, lint/mypy/test/build, niezależny reviewer i CI.

Ryzyka (docs/testing-strategy.md):
| Scenariusz / źródło | Wpływ | Prawdopodobieństwo | Test |
|---|---|---|---|
| Przejęcie chunka (REV-01/D-116) | wysoki | średnie | real Qdrant odmowa + oryginał |
| Niezgodny słownik daje błędne trafienia (REV-02) | wysoki | średnie | real Qdrant restart/utrata/wymiana |
| Obce fragmenty w wynikach/trace (D-02) | wysoki | średnie | API real Qdrant ACL + scope abuse i >50 obcych |
| Sekret lub query w logu/error (D-115/QA24) | wysoki | niskie | helper QA24 JSON/SSE/403 |
| Błędna fuzja/ranki lub degradacja (D-113) | średni | wysokie | oracle RRF i awaria embeddingu |
| Niekończący się lub niepoprawny SSE (D-114) | średni | wysokie | ramki/order/EOF/error |

Nie obniżamy głębokości testów. Trwały SQLite wymaga trwałego wolumenu; Render nie jest wdrażany w tym zadaniu. UUID nie odzyskuje utraconego słownika, tylko blokuje niebezpieczny start. Reindex wymaga osobnej decyzji właściciela. Nie zmieniamy cudzych branchy/katalogów ani konfiguracji wdrożenia.
