# review-decisions — rg-experiments-ui

Źródło ustaleń: `implementation-review.md`. Kanban: `review-decisions-kanban.html`.

## REV-001 — drill-down czyta produkcyjne GET /v1/chunks/{id}

- Finding: `implementation-review.md` ustalenie 1
- Severity: high
- Impact: correctness
- Decision: Fix differently
- Owner: cursor (wykonanie karty UI)
- Rationale: spec §6 i §9.4 każą dociągać treść przez `GET /v1/chunks/{id}` w ramach uprawnień. Karta UI nie dodaje backendu ani odczytu kolekcji `ragger_exp_*`. Ekran pokazuje nazwę kolekcji i komunikat, gdy API nie zwróci treści; plik wyniku nadal nie zawiera tekstu fragmentu.
- Status: verified
- Follow-up: osobny endpoint laboratorium tylko po decyzji właściciela
- Evidence: test drill-down GET oraz test błędu 404
- Re-evaluation trigger: runner/`--keep` i UI na wspólnym indeksie eksperymentalnym

## REV-002 — niepoprawny limit przebiegu

- Finding: `implementation-review.md` ustalenie 2
- Severity: high
- Impact: cost
- Decision: Fix now
- Owner: cursor
- Rationale: potwierdzenie kosztu wymaga skończonego limitu > 0
- Status: verified
- Follow-up: brak
- Evidence: test „blocks cost confirmation when the run limit is not a positive number”

## REV-003 — niepełna walidacja experiment-run.v1

- Finding: `implementation-review.md` ustalenie 3
- Severity: medium
- Impact: correctness
- Decision: Fix now
- Owner: cursor
- Rationale: ucięty plik ma dać alert, bez tabel
- Status: verified
- Follow-up: brak
- Evidence: test parsera i test UI na ucięty v1 oraz zły JSON

## REV-004 — mapa ciepła bez koloru

- Finding: `implementation-review.md` ustalenie 4
- Severity: low
- Impact: plan fidelity
- Decision: Fix now
- Owner: cursor
- Rationale: spec wymaga mapy ciepła; liczby zostają w komórkach
- Status: verified
- Follow-up: brak
- Evidence: tabela mapy z wartościami; kolor jest dodatkiem wizualnym

## REV-005 — pusta siatka vs CLI

- Finding: druga runda review, puste `chunks`/`top_k`
- Severity: medium
- Impact: cost
- Decision: Fix now
- Owner: cursor
- Rationale: potwierdzenie i CLI muszą używać tych samych sparsowanych list
- Status: verified
- Follow-up: brak
- Evidence: test „blocks cost confirmation when chunk or top_k lists are empty”

## REV-006 — kontrast mapy ciepła

- Finding: druga runda review, jasny tekst na półprzezroczystym tle
- Severity: low
- Impact: a11y
- Decision: Fix now
- Owner: cursor
- Rationale: zostaje ciemny tekst; tło nie przechodzi na jasny kolor tekstu
- Status: verified
- Follow-up: brak
- Evidence: komórki mapy bez zmiany koloru tekstu
