# Niezależny implementation-review — QA-05 (PR #6, origin/feat/r0-bench)

Zakres: `bench/src/ragger_bench/{match,search}.py`, `bench/tests/test_match.py`, wpis w roadmapie, dokumenty zmiany. Tylko odczyt; testy uruchomione w tymczasowym worktree (115 passed w `test_match.py`), worktree usunięty. Reviewer: sesja Claude (nie autor), niezależna od autora.

## Werdykt: **revise** (jeden major blokujący QA-22, dwa major na jakość pomiaru)

## Ustalenia

### REV-01 · major · `search.py:12-24`
`SearchFragment` dziedziczy po `Strict` (`extra="forbid"`), a prawdziwy `Fragment` z `/v1/search` ma pola `rank, chunk_id, title, section, score, source, stages`. Sprawdzone: `SearchFragment.model_validate({...pełny fragment wg OpenAPI...})` → `6 validation errors … Extra inputs are not permitted`.
**Scenariusz:** QA-22 woła API i parsuje odpowiedź tym modelem → wyjątek na pierwszym fragmencie; testy tego nie wykryją, bo budują fragmenty tylko czterema polami.
**Poprawka:** `model_config = ConfigDict(extra="ignore")` dla tego modelu (nie `Strict`) + test parsujący pełny fragment z przykładu OpenAPI.

### REV-02 · major · `normalize.py:49` (używane w `match.py:68`)
`contains_quote` to goły podciąg bez granic słów/liczb. Zweryfikowane: `"10 zł"` trafia w `"110 zł"`, `"5% rocznie"` w `"1,5% rocznie"`. W taryfach opłat to dokładnie ten typ błędu (inna kwota = inna odpowiedź), czyli fałszywe trafienia zawyżają hit@k.
**Poprawka:** dopasowanie z granicami (`(?<![\w,.])quote(?![\w])` na znormalizowanym tekście, albo sprawdzenie znaków sąsiadujących po `find`), + testy negatywne na liczby.

### REV-03 · major · `test_match.py:146-154`
Test golden jest w praktyce tautologią: cytat wstawiany dosłownie między „… kontekst …” i „… koniec …”, strona = `evidence.page`. Dowodzi tylko, że `normalize` nie psuje własnego wejścia; nie dowodzi, że cytat odnajdzie się w prawdziwym chunku (tabele Docling z `|` i dopełnieniem spacjami, podział wierszy, nagłówki tabeli powtórzone w chunku). Przy tym test ma 103 przypadki (88 niepustych case'ów z 100; golden-v1 to wersja `draft`/`pending`), a `evidence.md` pisze „115 parametryzowanych” — parametryzowanych jest 103, 115 to cały plik.
Zrobiłem sprawdzenie na prawdziwych stronach (`bench/corpus/pages`, gitignored): wszystkie 103 cytaty znajdują się na wskazanej stronie — to wartościowe, ale tego test w repo nie robi (strony nie są w CI).
**Poprawka:** (a) test lokalny/oznaczony skip-gdy-brak-cache na realnych stronach (cytat ∈ tekst strony `evidence.page`) oraz fragment = surowa strona/plasterek; (b) małe fixture'y tabel w stylu Docling w repo; (c) poprawić liczby w evidence.md.

### REV-04 · minor · golden-v1 vs dopasowanie
6 cytatów występuje na wielu stronach tego samego dokumentu (np. `- w serwisie iPKO` na 5 stronach; `Obsługa limitu debetowego` na str. 4 i 8). Przy chunku wielostronicowym (`page_end`) trafia dowolna strona z zakresu, więc krótki ogólnikowy cytat daje trafienie na złej stronie. To problem danych (QA-04), nie matchera — ale wart zgłoszenia przy przeglądzie golden (dłuższe/unikalne cytaty).

### REV-05 · minor · `normalize.py:29-44`
(a) `"e-\nmail"` normalizuje się do `email` i nie pasuje do cytatu `e-mail` (łącznik w złożeniu zjadany tylko po stronie chunka, gdy cytat pochodzi z jednowierszowej strony). (b) `"ter- minie"` (łącznik + spacja bez `\n`) nie jest sklejane → fałszywe chybienie. (c) `_TABLE_RULE` wycina także `----` w zwykłym tekście (`"karta ---- płatna"` ≡ `"karta płatna"`) — luźne, ale niegroźne. Sprawdzone ręcznie.
**Poprawka:** nie jest pilna; udokumentować jako znane ograniczenie albo dopasowywać dodatkowo wariant z zachowanym łącznikiem.

### REV-06 · minor · `match.py:92-94`
`match_any_evidence` preferuje `QUOTE_NOT_FOUND` nad `PAGE_OUT_OF_RANGE`. Gdy fragment z właściwego dokumentu zawiera cytat na złej stronie, a inny fragment ma właściwą stronę bez cytatu, raport mówi „quote_not_found” — mylące w diagnozie retrievalu. Dla raportu QA-22 warto rozróżnić „cytat jest, strona zła”. Nie ma też żadnego testu `match_any_evidence` dla tej priorytetyzacji.

### REV-07 · minor · `match.py:35-39`
Gdy `doc_id_map` zwraca `None` (nieznany UUID), funkcja cicho wraca do surowego `doc_id`; przy pominiętej mapie w QA-22 wszystko skończy jako `wrong_document`, bez sygnału o błędnej konfiguracji. Rozważyć wyjątek/jawny licznik nieodwzorowanych `doc_id`. Test `test_doc_id_uuid_mapping` pokrywa tylko ścieżkę udaną.

### REV-08 · minor · decyzja projektowa (plan/test)
`test_quote_split_across_chunks_*` utrwala, że cytat rozcięty granicą chunków nie jest trafieniem. To uczciwe dla `hit@k` na pojedynczym fragmencie, ale decyzja nie jest zapisana w planie/D-xxx (alternatywa: sklejanie sąsiednich chunków tego samego dokumentu). Dopisać do planu, żeby QA-22 nie interpretował tego jako błędu retrievalu. Test sam jest poprawny, ale zbudowany przez `replace` na stałej `ING_P1`, więc krucho związany z jej treścią.

### REV-09 · minor · proces
`implementation-review.md` autora oznaczył się jako werdykt PASS bez niezależnego reviewera (przyznane w nagłówku) — zgodne z AGENTS.md, ale roadmapa już oznacza QA-05 jako **Done**. Po poprawce REV-01..03 sensowniej oznaczyć Done dopiero po zielonym review. Brak rozpisanej mapy ryzyka (testing-strategy) dla scenariuszy „fałszywe trafienie/chybienie” z oceną waga/prawdopodobieństwo.

## Zgodność z kontraktami
- Pola dopasowania (`doc_id, page, page_end, text`) zgadzają się z `search.openapi.yaml` i `r0-contracts.md` (page_end null = jedna strona, `page_end >= page` — walidator odwzorowuje to). Poza REV-01 model zgodny.
- Zakres stron bez tolerancji ±1 — zgodny z kontraktem (strony 1-based PDF); wszystkie 103 dowody golden mieszczą się bez tolerancji na prawdziwych stronach.
- D-107 (bez lematów): zachowane; wspólna normalizacja z walidatorem — dobra decyzja, redukuje złożoność.
- Bezpieczeństwo: brak I/O, sekretów, sieci; deterministyczne. Brak uwag.
- Złożoność: `match_all_evidence` jest nieużywana i nietestowana — kandydat do usunięcia do czasu QA-22.

## Podsumowanie
Rdzeń (dokument → strona → cytat, kody chybień) jest czytelny i zgodny z kontraktem. Do poprawy przed zamknięciem: REV-01 (blokuje QA-22), REV-02 (fałszywe trafienia na liczbach), REV-03 (testy nie dowodzą tego, co twierdzą). Reszta to minor.