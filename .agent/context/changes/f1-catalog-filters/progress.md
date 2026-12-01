# F1 — katalog prywatny i grupowy

Rozszerzenie istniejącego GET o opcjonalny parametr `target` wynika z API-03
i `docs/ingest-api.md`. Plan obejmuje ustalenie widoczności przed pobraniem
metadanych joba, połączenie z poprzednimi filtrami i publikację kontraktu.
Katalog używa istniejących danych ACL. Zwykła grupa i prywatne miejsce zapisu
sesji mają różne znaczenie także wtedy, gdy użytkownicy należą do tej samej grupy.

| Scenariusz | Wpływ | Prawdopodobieństwo | Źródło i sprawdzenie |
|---|---|---|---|
| Ujawnienie dokumentu innego użytkownika lub grupy, również z kosza | wysoki | średnie | D-02, strategia testów §1. Sesje, współdzielone członkostwo i klucz API przez HTTP z SQLite |
| Błędne przypisanie starszego lokalnego dokumentu do widoku | średni | średnie | r0-contracts.md i ingest-api.md. Listy prywatna i grupowa z rzeczywistymi rekordami katalogu |
| Nieobsługiwany filtr zwraca cały katalog | średni | średnie | Kontrakt API-03. Odpowiedź 422 i kod validation_error |

Kod, kontrakty, testy i niezależny przegląd zakończone. Wyniki w
[evidence.md](evidence.md) i [przeglądzie](reviews/implementation-review.md).
