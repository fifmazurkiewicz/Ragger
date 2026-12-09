# Decyzje przeglądu

| Ustalenie | Decyzja | Weryfikacja |
|---|---|---|
| Brak aliasu podczas startu może utworzyć pustą kolekcję | Fix: sprawdzenie listy aliasów | brak gotowości przy brakującym aliasie |
| Zielona kolekcja może mieć niezgodny schemat lub słownik | Fix: porównanie wektorów, typów indeksów payload i markera BM25; procedura koordynacji zapisów | test Qdrant i instrukcja restore |
| Brak eksperymentu bez kluczy jest niewidoczny | Fix: komunikat przed ingestem, częściowa konfiguracja przerywa | test konfiguracji |
| Niepełne metadane nadpisań | Fix: normalizacja domyślnych wartości i wysyłka żądanego wariantu do backendu | walidacja przed ingestem |
| Błąd publikacji gubi wynik; 422 powtarza się dla kolejnych przypadków | Fix: zachowanie częściowego raportu i przerwanie dalszych zapytań | testy bench |
| Brak testu transportu Langfuse | Fix: sync, powtórzenie i powiązanie trace na transporcie testowym | tests/test_experiments.py |
| Serwer main odrzuca nadpisania pipeline; #234 nie obsługuje AG-02/AG-03 | Fix: jawne zależności w instrukcji i status QA-10 w toku; pola wymagają odpowiedniej wersji backendu | dry-run obejmuje nazwę, 422 zatrzymuje przebieg |
| Wymieszanie obserwacji backendu i eksperymentu w jednym trace bez wspólnego kontekstu OTLP | Fix: osobny trace elementu eksperymentu, backend_trace_id w metadanych | test dwóch przebiegów potwierdza oddzielne trace_id i identyfikator źródłowy |
