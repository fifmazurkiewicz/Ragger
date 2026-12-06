# QA-01 · obserwowalność R2

Jedno zaakceptowane zapytanie ma jeden trace, także gdy Answer uruchamia Search dla podpytań. Identyfikator pochodzi z API. Mierzymy rzeczywiste operacje, a przy braku kosztu od dostawcy pomijamy wartość. Identyfikacja promptu dotyczy treści faktycznie wybranej przez loader. Zbieramy tylko pytanie oraz techniczne metadane. Wysyłka jednej paczki po odpowiedzi chroni budżet czasu voice przed opóźnieniem Langfuse. Eksport best-effort może przepaść przy zerwaniu strumienia albo zatrzymaniu procesu.

| Scenariusz | Wpływ | Prawdopodobieństwo | Źródło i sprawdzenie |
|---|---|---|---|
| Awaria eksportu blokuje Search lub Answer | wysoki | średnie | D-120, ASGI + wadliwy transport |
| W paczce lub logu pojawia się klucz, nagłówek albo fragment | wysoki | niskie | strategia QA-24, syntetyczny sekret i inspekcja paczki |
| Równoległe żądania mieszają wyniki | wysoki | średnie | D-120, izolacja kontekstu i ID |
| Koszt, kandydat lub wersja opisuje inne wykonanie | średni | średnie | QA-01, testy na odpowiedziach atrap, fallback, SSE |
