# Implementation review — RG-doc-dates-titles

## Zakres i baza

Drugi przebieg diffu `origin/main...feat/rg-doc-dates-titles`; reviewer nie był
niezależny (ta sama sesja, bez delegacji). Prześledzono upload → SQLite → worker
→ chunki/search, list/detail, OpenAPI/semver i renderowanie UI.

## Wynik

**Approve.** Brak nieinformacyjnych findings wymagających disposition.

- Kryteria: addytywne pola katalogu, trwałe `updated_at`, bezpieczny fallback
  tytułu, wymagane `Fragment.title`, frontend i 2.1.0 są pokryte.
- Security/privacy: metadata jest traktowane jako nieufne; blank, ścieżki,
  control chars i nadmierna długość spadają do bezpiecznego stema; brak sieci.
- Zgodność: migracja backfilluje stare rekordy, istniejące pola pozostają.
- Testy: poziom odpowiada mapie ryzyk; rzeczywisty Qdrant sprawdzony osobno.
- Ograniczenie: parser metadanych PDF jest best-effort dla standardowego `/Title`;
  nietypowy lub nieczytelny zapis zgodnie z kontraktem używa nazwy pliku.
