# D-120 — domknięcie input trace

Zakres zatwierdzony przez właściciela: aktualizacja PR #13 względem main, pełne pytanie jako input i fragmenty jako output, regresje, dokumentacja, push i zielone CI. Bez force push i bez merge main.

Minimalna zmiana: jawny parametr input w istniejącym Tracer, wspólna ścieżka JSON/SSE w search_events. Bez nowych zależności. Ingest zachowuje techniczne metadane. Answer nie ma jeszcze backendowego endpointu — kontrakt do zastosowania przy R2.

Ryzyka (docs/testing-strategy.md, D-120/D-116):
- Brak pytania/fragmentów uniemożliwia analizę jakości: wpływ średni, prawdopodobieństwo wysokie (zgłoszona regresja). Testy API JSON/SSE: fragmenty, puste wyniki, błąd.
- Sekrety i wyjątki dostawcy w logach/eventach: wpływ wysoki, prawdopodobieństwo niskie. Istniejące testy QA-24 i test syntetycznego błędu; brak treści pytania w logach.
- Awaria Langfuse blokuje pracę: wpływ średni, prawdopodobieństwo średnie. Istniejące testy uszkodzonego sinka i transportu.

Nie obniżono głębokości testów. Architektura bez zmian: istniejący sink ingestion, uzupełnienie pól kontraktu D-120.
