# Decyzje przeglądu

| Ustalenie | Decyzja | Weryfikacja |
|---|---|---|
| Brak aliasu podczas startu może utworzyć pustą kolekcję | Fix: sprawdzenie listy aliasów | brak gotowości przy brakującym aliasie |
| Zielona kolekcja może mieć niezgodny schemat lub słownik | Fix: porównanie wektorów, typów indeksów payload i markera BM25; procedura koordynacji zapisów | test Qdrant i instrukcja restore |
| Brak eksperymentu bez kluczy jest niewidoczny | Fix: komunikat przed ingestem, częściowa konfiguracja przerywa | test konfiguracji |
| Niepełne metadane nadpisań | Fix: normalizacja domyślnych wartości i wysyłka żądanego wariantu do backendu | walidacja przed ingestem |
| Błąd publikacji gubi wynik; 422 powtarza się dla kolejnych przypadków | Fix: zachowanie częściowego raportu i przerwanie dalszych zapytań | testy bench |
| Brak testu transportu Langfuse | Fix: sync, powtórzenie i powiązanie trace na transporcie testowym | tests/test_experiments.py |
