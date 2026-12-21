# RG-doc-dates-titles — plan

## Cel i kryteria

- Addytywnie podbić kontrakt `/v1` do 2.1.0.
- Lista i szczegóły dokumentu zwracają łatwo dostępne `title`, `created_at` i
  `updated_at` jako ISO 8601; istniejący obiekt `document` pozostaje zgodny.
- Tytuł pochodzi z metadanych PDF/DOCX, gdy jest niepustym bezpiecznym tekstem,
  w przeciwnym razie z nazwy pliku bez rozszerzenia.
- `/v1/search` zachowuje pole `title` obok identyfikatora dokumentu i otrzymuje
  czytelny tytuł zapisany podczas ingestu.
- Frontend Raggera renderuje `title`, a nie nazwę pliku/identyfikator, w wynikach.
- OpenAPI, baseline i CHANGELOG opisują 2.1.0.

## Decyzja i trade-off

`Document.updated_at` będzie utrwalone w SQLite i zmieniane przy nowej wersji
dokumentu, usunięciu oraz przywróceniu. `DocumentSummary` dostanie top-level
`title`, `created_at`, `updated_at` jako addytywną projekcję dla prostych
klientów; źródłem prawdy pozostaje `document`. To dubluje trzy wartości w JSON,
ale pozwala klientom katalogowym użyć ich bez znajomości wewnętrznego modelu.

Tytuł odczytujemy lokalnie z właściwości dokumentu, bez sieci. Niepowodzenie lub
niebezpieczna/blank wartość nie blokuje uploadu — obowiązuje stem nazwy pliku.

## Ryzyka zmiany (uzupełnienie docs/testing-strategy.md)

Oceny bazują na zgłoszeniu RG-doc-dates-titles i istniejącym ryzyku katalogu UI.
Nie obniżają głębokości potwierdzonej mapy projektu.

| Scenariusz | Wpływ | Prawdop. | Głębokość |
|---|---|---|---|
| Klient sortuje „Najnowsze” po kolejności serwera, bo daty brak lub nie są ISO 8601 | średni | wysoki | behawioralny test API listy i szczegółu |
| Wynik pokazuje slug/stem mimo czytelnego tytułu w metadanych | średni | wysoki | behawioralny ingest→search dla PDF i DOCX oraz fallback |
| Re-ingest nie aktualizuje `updated_at` albo nadpisuje `created_at` | średni | średni | test wersji dokumentu z kontrolowanym zegarem |
| Złośliwy/zepsuty tytuł metadanych ujawnia ścieżkę lub łamie upload (abuse input) | średni | średni | test blank/path/control chars i fallback bez błędu |
| Addytywne pola łamią migawkę lub frontend nadal renderuje identyfikator | średni | średni | governance/OpenAPI + test komponentu UI |

## Etapy

1. Testy zachowania i parser tytułu metadanych.
2. Migracja/model/projekcja dat i propagacja tytułu do search.
3. Frontend, OpenAPI 2.1.0, baseline i CHANGELOG.
4. Weryfikacja, implementation review, PR i CI.

