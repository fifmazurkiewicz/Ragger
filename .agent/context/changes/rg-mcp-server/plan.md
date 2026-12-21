# Plan

## Ryzyka

| Scenariusz | Wpływ | Prawd. | Test |
|---|---|---|---|
| Klucz widzi cudzą grupę przez MCP | wysoki | średnie | abuse: obca grupa → forbidden, bez wyników |
| MCP omija scope/rate limit Bearera | wysoki | średnie | brak/zły klucz i read scope |
| Adapter rozjeżdża się z REST | średni | średnie | ten sam handler i wynik dla search/answer |
| Dowolna metoda/narzędzie poszerza powierzchnię | średni | niskie | tylko tools/list i dwa narzędzia |

## Etapy

1. Czerwone testy kontraktu i izolacji.
2. Minimalny adapter `/mcp`.
3. Dokumentacja, OpenAPI/diagram granicy.
4. Pełne bramki i implementation review.
5. Push i draft PR do main.
