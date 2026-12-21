# Implementation review — RG-qa10-langfuse-live

## Zakres

- Baza: merge-base z `origin/main` (`d8e74354`).
- Zakres: nowy launcher i runbook live, wpis QA-10 w roadmapie, dokumentacja
  bench oraz change-local records.
- Przegląd wykonano jako jawny drugi przebieg w tej samej sesji; nie był
  niezależny. Nie użyto subagenta zgodnie z aktywną zasadą pracy.

## Wynik: APPROVE WITH EXTERNAL BLOCKER

Nie znaleziono defektu wymagającego decyzji review. Launcher reużywa istniejące,
przetestowane granice `sync`, `run` i `compare`, nie wypisuje wartości sekretów,
zatrzymuje się na brakujących kluczach przed ingestem i domyślnie wskazuje
niewspółdzielony port 8010. Dokumentacja wymaga twardego limitu dostawcy 0,20 USD
przed płatnym smoke.

Live acceptance pozostaje niespełnione z przyczyny zewnętrznej: w lokalnym
`.env` nie ma obu kluczy Langfuse. Nie jest to finding implementacji ani zgoda
na oznaczenie QA-10 jako Done; roadmapa poprawnie pozostaje `In progress`.

## Pokrycie planu i dowody

- Jedno polecenie sync → 1-case run → compare: pokryte launcherem.
- Idempotencja itemu: pokryta testami stabilnego UUID i dwóch sync/run.
- Bezpieczny preflight: pokryty testem częściowych kluczy i lokalnym
  uruchomieniem bez kluczy.
- Testy/lint/typy: wyniki w `../evidence.md`.
- Live eksperyment, powtórzenie i sprawdzenie UI Langfuse: BLOCKED.

## Bezpieczeństwo i prywatność

Brak nowych sekretów i telemetrii. `.env` jest przekazywany wyłącznie opcją
`uv --env-file`; wartości nie trafiają do argv raportowanego przez runner,
raportów ani dokumentacji. Dane golden są wysyłane dopiero po jawnym wykonaniu
receptury z kluczami właściciela.

## Drugi przegląd 2026-12-21 (po scaleniu main; nie niezależny)

Znalezione i naprawione w tym przyroście:

1. Backend wysyłał ślady na `/api/public/ingestion`, wyłączone w Cloud 2026-11-16 → OTLP/HTTP.
2. Trace miał treść pytania jako input (D-120) wbrew poleceniu właściciela → usunięte (D-137).
3. Eksperyment wysyłał tytuły i metadane fragmentów z indeksu → tylko ID, strony, ranki, score'y.
4. Skrypt nie znajdował raportu (CLI wypisuje ścieżkę bezwzględną) → poprawione, sprawdzone z atrapą `uv`.
5. Eksperyment bez `decider` nazywał się `drex_max` → `gemini_decisions`.

Weryfikacja: ruff/format/mypy backend i bench PASS; pytest backend 1000 passed, 5 skipped (własny Qdrant
`:26345`, usunięty); bench PASS. Niesprawdzone: live Langfuse (brak kluczy), w tym Basic auth na OTLP
(dokumentacja opisuje dziś Bearer + `langfuse-project-id`) i wygląd atrybutów w UI.
