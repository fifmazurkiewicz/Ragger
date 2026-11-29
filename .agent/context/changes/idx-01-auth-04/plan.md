# Plan IDX-01 + AUTH-04
Cel: bezpieczny indeks Qdrant. Spec: frame.md, docs/r0-contracts.md i zlecenie.
Stack: Python 3.12, qdrant-client==1.16.2, Qdrant v1.16.3, pytest.
Wykonanie natywne; przegląd niezależny po implementacji.

- [x] Testy czerwone: provisioning, ACL dense/sparse, upsert i widoczność.
- [x] Adapter, centralny filtr, gotowe wektory; pin i lock zależności.
- [x] Lifespan FastAPI i jawny stan gotowości, /health bez zależności.
- [x] CI service container 1.16.3 i integration marker wymagany w CI.
- [x] Testy/linty/type/build, celowe złamanie ACL i przywrócenie.
- [x] Dokumentacja i diagram Archify, roadmap i tablice, review, commit/push/CI.

## Ryzyka i testy
| Scenariusz / źródło | Wpływ | Prawdop. | Weryfikacja |
|---|---|---|---|
| Cudzy owner/group ujawniony, scope poszerza ACL / D-02,D-116 | wysoki | średnie | real Qdrant dense+sparse, cudzy scope, brak principal/ACL |
| completed mimo braku widoczności / SH-13 | średni | średnie | readback, retry, błąd providera i serwera |
| Niezgodna kolekcja lub utrata danych / qdrant.json | wysoki | niskie | real provisioning dwa razy, mismatch bez kasowania |
| Błędne wektory nadpisują paczkę / zlecenie | średni | średnie | walidacja przed zapisem: brak/extra ID, wymiar, NaN, sparse |
| Niedostępny Qdrant / health contract | średni | średnie | startup degraded i liveness |
Nie obniżamy żadnych ocen ani istniejącej głębokości testów.
