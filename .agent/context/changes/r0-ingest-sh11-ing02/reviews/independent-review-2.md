# Review 2: ING-03 i poprawki po review (`origin/feat/r0-ingest`, zakres 8a68ad1..8cd8fda)

**Werdykt: revise.** Zakres: commity 6d626e1, aee2961, e391cb3, 8cd8fda. Przeczytałem je przez `git fetch` i `git show`/`git diff`, bez checkoutu, commita i pusha. Recenzent jest niezależny od autora. Recenzent jest tą samą rodziną modeli co poprzednia recenzja i nie jest osobnym agentem.

Dobre strony:
- `Chunk` jest zgodny z `ragger.contracts.Chunk`. `path` jest równe `title` albo `title › section`, `page >= 1`, hash to SHA-256 tekstu, `owner_id="local"` i `group_ids=()`.
- Puste chunki są odrzucane w `append_chunk` (`chunking.py:69-71`).
- Duże tabele są dzielone wierszami z powtórzonym nagłówkiem i separatorem. Syntetyczna tabela 200 wierszy dała 3 chunki (7890, 7942 i 6515 znaków), każdy zaczyna się od `| A | B |\n|---|---|`.

Jest jednak defekt, który wywraca ingest, i dwa, które cicho psują cytowanie strony. To właśnie `page` jest podstawą cytowania. Testy chunkingu nie działają w CI.

## Dowód, ograniczenia

Uruchomiłem lokalnie `chunking.py`, `docling.py` i `contracts/chunks.py` wyciągnięte przez `git show` do katalogu scratchpad. Użyłem `backend/.venv` (pydantic 2.14.4) i danych syntetycznych (`IngestPdfResult` złożony ręcznie). Pliki są w `…/scratchpad/rv/t.py`.

Nie uruchamiałem testów repo, bo ich nie ma w środowisku bez checkoutu. Nie uruchamiałem prawdziwego Doclinga na korpusie PKO. Zachowania zależne od realnego wyjścia Doclinga są oznaczone jako „do potwierdzenia na korpusie".

## Ustalenia, od najpoważniejszych

**REV-09 · major · `backend/src/ragger/ingest/chunking.py:117`, `backend/src/ragger/ingest/docling.py:36-40`**
- **Problem:** `chunking.py` mapuje n-ty blok `|…` w markdownie na `ingested.tables[n]`. `ingest_pdf` po poprawce REV-07 usuwa tabele z `page < 1` (`if page >= 1`), więc lista jest krótsza niż liczba bloków w markdownie. Dochodzi to, że każdy akapit zaczynający się od `|` też liczy się jako „tabela".
- **Scenariusz awarii (potwierdzony na danych syntetycznych):**
  - Markdown ma 2 tabele, a pierwsza bez proweniencji została odfiltrowana. Wynik to `IndexError: tuple index out of range`, więc cały ingest dokumentu pada.
  - Tak samo dla markdownu z jedną tabelą i `tables=()`.
  - Tak samo dla akapitu z linią `| not table`.
  - Gdy `IndexError` się nie zdarzy, druga tabela trafia pod sekcję pierwszej, bo indeksy się przesuwają. Cichy błąd metadanych.
- **Zła kompensacja:** Blok „jeśli są tabele, a nie powstał żaden chunk tabelowy, dodaj wszystkie" (`chunking.py:128-138`) maskuje rozjazd tylko w jednym przypadku (0 dopasowań). Gdy dopasowań jest część, brakujące tabele znikają bez śladu.
- **Poprawka:**
  - Nie filtruj w `ingest_pdf`. Zachowaj tabele z `page=0` (albo `None`) i zdecyduj o stronie w chunkingu.
  - Albo dopasowuj bloki do tabel po treści, bo `IngestTable.index` jest już zachowany.
  - Gdy liczba bloków tabelowych w markdownie nie zgadza się z `len(tables)`, zgłoś czytelny błąd zamiast `IndexError`. Nie ukrywaj tego fallbackiem.
  - Rozważ budowanie chunków z elementów dokumentu Doclinga (tekst i tabele z proweniencją) zamiast ponownego parsowania markdownu.

**REV-10 · major · `chunking.py:287-305` (`_page_span`)**
- **Problem:** `page` i `page_end` chunków tekstowych to heurystyka. Dla każdej linii ≥12 znaków bierze się pierwszą stronę, której markdown zawiera tę linię. Potem `page = min`, a `page_end = max`. Jedna powtarzalna linia (stopka, nagłówek strony, powtarzające się zdanie regulaminu) wskazuje stronę pierwszego wystąpienia. Dokument nie ma w tym miejscu żadnej kotwicy.
- **Scenariusz awarii (potwierdzony na danych syntetycznych):** Chunk leży na stronie 3 i zawiera linię z p.1 i p.3. Wynik to `page=1, page_end=3`. Cytat w odpowiedzi i link do PDF otwierają złą stronę, a właśnie to jest cecha produktu.
  - Brak dopasowania (lista punktowana, kursywa, inne zapisy znaków w markdownie strony i dokumentu) daje `min(pages)`, czyli pierwszą stronę dokumentu. Nigdy nie zwraca błędu ani nie zaznacza niepewności. Pokazane na danych: `- pozycja listy krotka` w dokumencie ze stronami 3 i 4 dostaje `page=3` bez żadnego dopasowania.
  - Linie krótsze niż 12 znaków są pomijane, więc chunk z samymi krótkimi liniami też dostaje `min(pages)`.
- **Poprawka:**
  - Preferowane: weź stronę z proweniencji elementów Doclinga (`item.prov[].page_no`) i przenieś ją na chunk.
  - Minimum: monotoniczny kursor, czyli szukaj od strony poprzedniego chunka w przód, a nie od początku dokumentu. Przy braku dopasowania użyj strony poprzedniego chunka, nie `min(pages)`.
  - Test kontraktowy z mockiem stron (zalecał go też sam autor w `implementation-review-ing03.md`).

**REV-11 · major · `chunking.py:117-126`, `ragger_docling/convert.py` (`tables_markdown`)**
- **Problem:** Wszystkie części podzielonej tabeli dostają `page = table.page` (strona z `prov[0]`) i `page_end=None`.
- **Scenariusz awarii:** Tabela rozciągnięta na kilka stron, a taka jest właśnie „duża tabela dzielona wierszami". Cytat każdej części wskazuje stronę początku, choć wiersze są dalej. Pokazane: tabela na 3 chunki ma wszystkie `page=1, page_end=None`.
- **Poprawka:** Zapisz w `IngestTable` pierwszą i ostatnią stronę z `prov`, i ustaw `page_end` w chunku. Jeśli Docling daje strony per komórka, przypisuj strony per kawałek. W przeciwnym razie udokumentuj ograniczenie w `progress.md`.

**REV-12 · major · `backend/tests/test_chunking.py`, `.github/workflows/ci.yml:42-56`**
- **Problem:** Cały `test_chunking.py` jest pomijany bez korpusu `dane/PKOBP` (`pytestmark = skipif`), a korpus jest poza gitem. Job `backend-ingest` uruchamia tylko `test_ingest_docling_ci.py` i `test_ragger_docling_options.py`. W zielonym CI nie ma więc ani jednego testu chunkingu. „13 passed" jest lokalne i wymaga korpusu PKO.
- **Co testy nie dowodzą:**
  - Podział tabel: `if len(wide_parts) >= 2:` (`test_chunking.py:112`) jest warunkowy. Jeśli podział nie nastąpi, test przechodzi bez żadnej asercji. Test nie dowodzi głównego wymagania zadania.
  - Asercje `multi or any(...)` (`:84`) i `all(c.page >= 1)` (`:73`) są tautologiczne. `Chunk` sam to waliduje.
  - `page_end` testowany tylko jako `None or >= page` (też zagwarantowane przez walidator).
  - Hash oblicza się tym samym kodem co implementacja.
  - Brak testu na: rozjazd tabel (REV-09), zły `page`, tekst dłuższy niż 1500 znaków, pusty markdown, tytuł z `\`.
- **Poprawka:**
  - `chunking.py` importuje tylko `IngestPdfResult` z `docling.py`, a ten importuje Doclinga leniwie. Testy jednostkowe na ręcznie złożonym `IngestPdfResult` działają więc w domyślnym CI backendu, bez torcha i korpusu.
  - Usuń `importorskip("ragger_docling")` z tych testów.
  - Dodaj scenariusze z `t.py` jako testy: podział 200 wierszy (każdy kawałek zaczyna się od nagłówka i separatora, suma wierszy zgadza się z wejściem), rozjazd tabel, powtórzona linia na stronach, tytuł podany przez wywołującego.
  - Testy z korpusem zostaw jako dodatkowe.

**REV-13 · minor · `chunking.py:52, 94-96, 143-151`**
- **Pusty markdown:** `_extract_title` rzuca surowy `ValueError("empty markdown")`. Przy D-24 (bez OCR) skan bez warstwy tekstowej daje pusty markdown, więc to realna ścieżka produktu. Ingest powinien zakończyć job czytelnym błędem („PDF bez warstwy tekstowej"), nie wyjątkiem z `chunking.py`. Zdefiniuj to i dodaj test.
- **Tytuł zawsze zjada pierwszy nagłówek:** `title_heading_consumed` ignoruje to, że wywołujący podał `title=`. Dokument zaczynający się od `## 1. Wstęp` traci tę sekcję (pokazane: `title="Doc"` daje `section=None`). Zjadaj pierwszy nagłówek tylko wtedy, gdy tytuł został z niego wyprowadzony.
- **Tytuł z `\` lub z początkowym `/`:** `Chunk` odrzuca go (`ValidationError: invalid title`), cały ingest pada. Pokazane na `# Regulamin\_X`. Czy Docling ucieka `_` w markdownie — do potwierdzenia na korpusie. Znormalizuj tytuł (usuń `\`, ucięcie do 200 znaków jest w kodzie) albo przechwyć wyjątek.

**REV-14 · minor · `chunking.py:197-284`**
- **Nagłówek tabeli większy niż limit:** Daje chunk dłuższy niż `MAX_TABLE_CHARS` (pokazane: 11409 znaków dla nagłówka 200 kolumn). Limit jest więc miękki. Warto to zapisać obok D-78.
- **Tekst bez spacji nad limitem:** Pojedyncza linia dłuższa niż 1500 znaków jest cięta co 1500 znaków w środku słowa. Pokazane: dwa chunki po 1499 znaków. To akceptowalne jako ostateczność, ale jest niezauważone w dokumentacji.
- **Tabela bez separatora:** Idzie przez `_split_text` i traci strukturę tabeli. Dozwolone, ale bez testu.
- **Fallback tabel:** Zob. REV-09; usuń go przy poprawce mapowania.

**REV-15 · minor · dokumentacja i stan procesu**
- `reviews/implementation-review-ing03.md` mówi „Lokalny `Chunk` … Bez importu `ragger.contracts`", co jest nieaktualne. Kod importuje `ragger.contracts.chunks.Chunk`. Review ma werdykt approve bez ustaleń i jest drugim przebiegiem tego samego autora (jawnie tak opisanym). Treść trzeba poprawić.
- REV-03: `review-decisions.md` ma status „in progress" (brak `docker build` i rozmiaru obrazu), a `docs/roadmap.md` oznacza SH-11 jako Done, powołując się na CI 46237434288. CI nie buduje obrazu Dockera, więc to nie jest dowód. Zmień SH-11 na „Done (bez weryfikacji docker build)" albo zrób `docker build` i podaj rozmiar.
- REV-04: dyspozycja zakłada re-extract wielostronicowych PDF na korpusie i diff względem cache. `progress.md` zostawia to „na następny `bench extract --force`". To otwarte ryzyko, nie zamknięcie.
- Brakuje znaku końca linii w `.dockerignore` i `packages/ragger-docling/pyproject.toml`.

## Stan poprawek REV-01…08

| ID | Stan | Uwagi |
|---|---|---|
| REV-01 | Zamknięte | `PdfPipelineOptions(do_ocr=ocr)`, `ocr=False` domyślnie. Test z mockiem sprawdza oba warianty. |
| REV-02 | Zamknięte | Root `.dockerignore` obejmuje `dane`, `.git`, `.env*`, `**/.venv`, `**/node_modules`. |
| REV-03 | Częściowo | Tory CPU (`explicit` index, 0 wystąpień `nvidia` w `backend/uv.lock`), warstwy z `--no-install-project`, `HF_HOME=/data/huggingface` są. Nie ma `docker build` ani rozmiaru obrazu. Zob. REV-15. |
| REV-04 | Kształt zamknięty | `{n: pages.get(n, "") for n in 1..page_count}` przywraca stary kształt. Re-extract na korpusie jest niewykonany. Zob. REV-15. |
| REV-05 | Zamknięte dla ING-02 | Fixture `ingest-ci.pdf` i job `backend-ingest`. Asercja `in_table or "wartosc-1" in result.markdown` jest słaba, ale akceptowalna. Dla ING-03 nadal brak testów w CI (REV-12). |
| REV-06 | Zaakceptowane | Wymaganie ING-01 w `progress.md`, zgodnie z dyspozycją. |
| REV-07 | Docstring jest, ale poprawka wprowadziła regresję | Filtr `page >= 1` w `ingest_pdf` powoduje REV-09. |
| REV-08 | Częściowo | Dokumentacja o jobie `backend-ingest` jest. Zob. brakujące końce linii w REV-15. |

## Zgodność z zadaniem i decyzjami

- **Tabele:** Duża tabela jest dzielona wierszami z nagłówkami (D-78), potwierdzone na danych syntetycznych. `page` i `page_end` tabel są jednak mało wiarygodne (REV-11).
- **`path`, brak pustych chunków, zgodność z `Chunk`:** Zgodne (zob. wyżej).
- **`page`/`page_end` tekstu:** Niezgodne z potrzebą cytowania (REV-10).
- **Bezpieczeństwo i prywatność:** Brak nowych zagrożeń. Chunking jest czystą funkcją bez I/O, `owner_id="local"` i pusty ACL zgodnie ze spec SH-13. Treść dokumentu jest traktowana jako dane.
- **Zbędna złożoność:** Fallback „dodaj wszystkie tabele" (`chunking.py:128-138`) i ponowne parsowanie markdownu, gdy Docling zna strukturę dokumentu. Zob. REV-09 i REV-10.

## Wymagane przed zatwierdzeniem

1. REV-09 (crash i przesunięcie indeksów), REV-10 (strona tekstu), REV-11 (strona tabel).
2. REV-12: testy jednostkowe chunkingu w CI bez Doclinga i korpusu.
3. REV-13…15 do uzgodnienia z właścicielem. REV-15 (stan Done wobec niezweryfikowanego `docker build`) wymaga decyzji właściciela.

Zgodnie z AGENTS.md każde ustalenie wymaga dyspozycji w `reviews/review-decisions.md`. Zgodnie z zadaniem nie zapisywałem tego pliku ani niczego poza tym raportem.
