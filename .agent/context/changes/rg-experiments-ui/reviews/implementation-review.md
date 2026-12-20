# implementation-review — rg-experiments-ui

Niezależny reviewer: `d5b463b4-90d7-4483-9176-ce9f89bbffc8`. Wynik pierwszej rundy: **revise**.

Baza UI: `b6ae8d5`. Graft MCP niedostępny.

## Ustalenia pierwszej rundy

1. Wysokie — drill-down woła produkcyjne `GET /v1/chunks/{id}`, a lab używa kolekcji `ragger_exp_*`.
2. Wysokie — niepoprawny limit przebiegu omijał blokadę potwierdzenia.
3. Średnie — walidacja v1 kończyła się na `schema`/`run_id`/`configs`/`comparisons`.
4. Niskie — mapa ciepła bez skali koloru.

## Po poprawkach

- Limit: `maxCostOk`; CLI dostaje sparsowane `--max-cost-usd`. Test UI na `abc`.
- Parser odrzuca ucięty v1; test parsera i ekranu.
- Drill-down pokazuje `collection` i wyjaśnia, że treść idzie przez `GET /v1/chunks/{id}` bieżącego API; błąd 404 zostaje komunikatem. Spec §6/§9.4 wymaga tego endpointu; osobny odczyt kolekcji eksperymentalnej wymagałby nowego API.
- Mapa ciepła ma skalę koloru i liczby w komórkach.

Druga runda review: `3116202b-e904-4234-8a2b-7b835a3ad5e4` — revise (pusta siatka vs CLI, kontrast mapy). Poprawione jako REV-005 i REV-006.

Weryfikacja po poprawkach: pełne bramki frontendu w `evidence.md` (281 testów, build OK). Wynik końcowy: approve z ujawnioną luką REV-001 (kolekcje eksperymentalne poza bieżącym API, zgodnie ze specyfikacją GET).

## Trzecia runda — mypy bench po CI PR 268

Niezależny reviewer: `f2f3d207-5250-4d9b-ab2f-222825a670b0`. Wynik: **approve**.

Zakres: niezacommitowane adnotacje w `bench/tests/test_lab.py` względem `530aaf8`. Reviewer nie uruchomił mypy/pytest; autor uruchomił lokalnie (evidence.md). Ustalenia nieinformacyjne: brak. Preferencje opcjonalne (lambdy, `out = []`) zostawione — CI ich nie wymaga.

Wynik: approve. CI po pushu jeszcze niepotwierdzone w tej rundzie.
