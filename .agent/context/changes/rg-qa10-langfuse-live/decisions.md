# Decyzje

1. Reużyć istniejące `sync`, `run` i `compare` zamiast tworzyć drugi runner.
2. Dodać jeden skrypt orkiestrujący, który ładuje sekrety wyłącznie przez
   `uv --env-file`; nie parsuje ani nie `source`'uje `.env`.
3. Synchronizować pełny dataset przed smoke. Stabilny identyfikator elementu
   sprawia, że powtórzenie aktualizuje ten sam rekord, a osobny eksperyment
   zachowuje historię każdego pomiaru.
4. Porównanie do baseline jest obowiązkową końcową bramką skryptu.
5. Live acceptance wymaga własnego backendu/Qdrant na niewspółdzielonych
   portach oraz kluczy właściciela; brak kluczy jest blockerem, nie sukcesem.
