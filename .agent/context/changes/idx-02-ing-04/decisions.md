# Decyzje

- httpx AsyncClient wstrzykiwany; timeout per request, bez retry płatnych żądań.
- Cache zapytań: ograniczony LRU w pamięci instancji, kopie wektorów, bez cache błędów.
- SQLite utrwala append-only lemat→uint32 i metadane wersji/parametrów.
  Transakcje zapobiegają rozbieżnym ID przy kilku instancjach. Brak wzrostu słownika
  dla zapytań; OOV pomijane.
- BM25 TF = tf*(k1+1)/(tf+k1*(1-b+b*dl/avgdl)), bez IDF.
  k1=1.2, b=.75, stałe avgdl=256 lematów, wspólne dla dokumentów i zapytań.
  Stałe odniesienie zamiast zmiennej średniej korpusu eliminuje cichy dryf
  już zapisanych wektorów przy kolejnym ingescie. Zmiana wymaga reindeksacji.
- Provider tekstowy komponuje oba kodery z istniejącym QdrantIndex; nie zmienia Protocol.
- Model spaCy ładowany lokalnie na pierwsze użycie; nigdy pobierany w runtime.
- Konfiguracja i brak modelu nie mogą zepsuć /health; indeksowanie fail closed.
- Alternatywy odrzucone: hashowanie terminów (kolizje), dynamiczne avgdl (reindeks),
  zmiana Protocol (łamie równoległy ingest).

Zaakceptowane przez koordynatora.
