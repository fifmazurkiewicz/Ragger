# Plan wykonania

Zaakceptowane przez koordynatora. Wykonanie native w bieżącej sesji.

1. Testy red: fake httpx transport, batch/order/dimension/timeout/cache; socket guard.
2. OpenRouterEmbeddings.embed_documents(texts), embed_query(text): 1024 finite,
   bezpieczny IndexingError(embedding_unavailable), bounded batch i LRU.
3. PolishBM25.document/query: wspólny tokenizer spaCy PL, SQLite terms+metadata,
   trwałe ID, TF bez IDF, OOV i puste wektory, niezgodność parametrów odrzucona.
4. TextVectorProvider + TextChunkIndexer przez QdrantIndex; lifespan podpina adapter.
   Duplicate IDs i brak gotowości przed płatnym żądaniem, empty no-op.
5. Smoke osobnym skryptem: 3 fragmenty PKO + 3 pytania, jedna ograniczona paczka,
   usage i cena katalogowa/cost; bez klucza/tekstów w output. Budżet <0.20 USD.
6. Docs, diagram Archify, roadmap + render board, review niezależnego agenta,
   poprawki, lint/mypy/pytest/build, commit/push wyłącznie feat/r0-search i CI.

## Ryzyka i scenariusze (źródła: r0-contracts, D-22/D-46, testing-strategy)

| Scenariusz | Wpływ | Prawdopodobieństwo | Weryfikacja |
|---|---|---|---|
| Test przypadkiem kupuje embedding (abuse) | wysoki | średnie | socket guard, fake transport, blokada z kluczem syntetycznym |
| Sekret/tekst z błędu providera ujawniony | wysoki | średnie | odmowy/timeout/malformed bezpieczny kod |
| Timeout/błąd batch kończy ingest sukcesem | średni | średnie | fake provider + adapter, brak upsert |
| Inny lemat/ID po restarcie psuje wyszukiwanie | średni | średnie | PL fleksja, trwałość SQLite, OOV, mismatch |
| IDF naliczony dwa razy | średni | średnie | niezależny numeryczny oracle TF |
| Cache miesza zapytania/pozwala mutować wynik | średni | średnie | różne teksty, limit, kopie, retry błędu |

Oceny potwierdzone przez koordynatora; nie obniżają głębokości testów.
