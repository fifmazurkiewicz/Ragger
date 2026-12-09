# QA-10 i OPS-02

1. Synchronizować przypadki według stabilnego identyfikatora, linkować trace wyszukiwania do eksperymentu. Smoke jednego przypadku, bez modeli.
2. Utworzyć snapshot jednej kolekcji, odtworzyć pod nową nazwą, porównać dane i przełączyć alias w jednej operacji. Zachować źródło do rollbacku.
3. Niezależny przegląd, PR i CI.

| Ryzyko | Wpływ / prawdopodobieństwo | Weryfikacja |
|---|---|---|
| Powtórny sync duplikuje pytanie lub łączy z innym przypadkiem (QA-10) | średni / średnie | stabilny identyfikator w sync i eksperymencie |
| Nadpisanie indeksu podczas restore albo utrata dostępu przy podmianie (OPS-02) | wysoki / średnie | prawdziwy Qdrant, odmowa nadpisania i odczyt przez alias |
| Dane spoza zamierzonego projektu przy niepełnej konfiguracji kluczy (QA-24) | wysoki / niskie | odmowa przy częściowej konfiguracji |
