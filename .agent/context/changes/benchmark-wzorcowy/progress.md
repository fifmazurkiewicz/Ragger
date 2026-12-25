# benchmark-wzorcowy

Cel: zamrożony, fikcyjny dokument + golden set 20 pytań do porównywania mechanizmów.

## Decyzje

- Układ `benchmarks/wzorcowy-bank/` = `ragger-bench --root`; istniejące skrypty bez nowych trybów.
- `Evidence.chunks` (opcjonalne, pomijane gdy puste): chunk_id + content_hash w golden secie.
  Dopasowanie dalej po dokumencie, stronie i cytacie.
- Naprawa: runner wysyłał `X-API-Key`, backend przyjmuje tylko `Authorization: Bearer` (D-12).
- Indeksacja na własnym backendzie (port 8031, własny `RAGGER_DATA_DIR`, kolekcja
  `benchmark_wzorcowy`); współdzielony stos i istniejące grupy nietknięte.

## Scenariusze ryzyka (wpływ / prawdopodobieństwo; oceny do potwierdzenia przez właściciela)

| Scenariusz | Ocena | Źródło | Sprawdzenie |
|---|---|---|---|
| Golden set rozjeżdża się z PDF i porównania kłamią | średni / średnie | README benchmarku | `test_wzorcowy_bank` |
| Ewaluacja z kluczem API kończy się 401 | średni / średnie | D-12 | test nagłówka Bearer |
| Dokument przypomina realny bank | wysoki / niskie | polecenie właściciela | fikcyjna nazwa, wyszukiwanie w sieci, przegląd treści |
| Klucz API trafia do repo | wysoki / niskie | AGENTS.md | klucze w `.local/`, Gitleaks w CI |

## Weryfikacja

- PDF: 21 stron, 9 tys. słów; grupa `benchmark-wzorcowy`; 108 chunków.
- `ragger-bench validate`: 20/20; ewaluacja: tabela w README benchmarku.
- Przegląd implementacji: drugi przebieg autora, nie niezależny.

## Do decyzji właściciela

- Filtr Gemini Decisions daje fałszywy abstain w 3/17 przypadkach (kp-03, kp-13, kp-14).
- Przejrzenie przypadków (`review_status: pending`).
