# Plan — QA-05 dopasowanie dowodu do fragmentu

**Status:** zaakceptowane przez koordynatora (2026-11-29)

## Cel

Deterministyczne dopasowanie `expected_evidence` (dokument + strona + cytat) do
fragmentu `/v1/search` (`doc_id`, `page`, `page_end`, `text`) w pakiecie `bench/`,
pod QA-22 (`ragger-bench run`).

## Kontrakt fragmentu

Źródło: `docs/api/search.openapi.yaml` (gałąź `feat/r0-search` — zgodne z `main`
w polach match). Model `SearchFragment`: `doc_id`, `page`, `page_end`, `text`.

## Reguły dopasowania

1. Dokument: `evidence.doc` rozwiązywany przez manifest (`id` lub `file`);
   `fragment.doc_id` mapowany opcjonalnie z UUID SQLite na `id` manifestu.
2. Strona: `evidence.page ∈ [fragment.page, fragment.page_end ?? fragment.page]`.
3. Cytat: `contains_quote(fragment.text, evidence.quote)` — ta sama normalizacja
   co D-107 (NFKC, casefold, łączniki, cudzysłowy, `|` tabel, zwinięte białe znaki),
   z granicami tokenów na znormalizowanym tekście (bez podciągów kwot/liczb, REV-02).
   Lematy spaCy zostają na wspólną implementację z ING-04 (chunki API zwracają surowy
   markdown wg kontraktu R0).
4. **Cytat rozcięty granicą chunków (D-119, REV-08):** pojedynczy fragment nie trafia,
   jeśli pełny cytat nie mieści się w `text` jednego chunka. QA-22 raportuje
   `quote_not_found` / brak hit@k — to nie jest samodzielny sygnał błędu retrievalu;
   ewentualne sklejanie sąsiednich chunków poza zakresem QA-05.
5. Wynik: `EvidenceMatchResult(hit, miss_reason)` z kodami:
   `wrong_document`, `page_out_of_range`, `quote_not_found`, `empty_fragment_text`.

## Pliki

- `bench/src/ragger_bench/search.py` — model fragmentu
- `bench/src/ragger_bench/match.py` — `match_evidence`, `match_any_evidence`
- `bench/tests/test_match.py` — brzegi syntetyczne + golden-v1

## Testy

- Brzegi: granica chunków, tabela markdown, pusty tekst, zakres stron, zły doc, UUID map.
- Fixture Docling (tabele z `|`) osadzające cytaty bez tautologii (REV-03).
- Golden-v1: smoke na syntetycznym chunku; opcjonalnie cały zestaw na `corpus/pages`
  (skip gdy brak cache lokalnego).

## Znane ograniczenia normalizacji (REV-05)

- Łącznik zełty tylko przy łamaniu wiersza (`e-\nmail` → `email`); cytat `e-mail` może
  nie trafić w chunk bez nowej linii.
- `ter- minie` (łącznik + spacja) nie jest sklejane.
- Sekwencje `----` w prose traktowane jak separator tabeli markdown.

## Poza zakresem

- `ragger-bench run`, wywołania HTTP, spaCy w CI.