# Review 3: ING-01 + ING-05 i poprawki review-2 (`origin/feat/r0-ingest`, zakres 8cd8fda..a304f51)

**Werdykt: revise** (2 majory w zakresie zadania; po ich naprawie i dwóch testach: approve po poprawkach).

Zakres: `b632461` (ING-01/05) i `a304f51` (poprawki REV-09..13). Czytałem przez `git fetch` i `git diff`/`git show`. Testy uruchomiłem w tymczasowym `git worktree --detach` z istniejącym `backend/.venv` i usunąłem go po przeglądzie. Bez commita i pusha. Recenzent jest tą samą rodziną modeli co poprzednie recenzje i nie jest osobnym agentem.

## Dowód i ograniczenia
- `pytest tests --ignore=tests/test_chunking.py`: 37 passed, 3 skipped. W tym środowisku nie ma Doclinga ani korpusu PKO, więc `test_chunking.py` i testy z prawdziwym Doclingiem nie biegły.
- Sondy na kodzie z brancha (skrypty w scratchpadzie): `_page_span`, wyścig SSE, handler 422, nazwy plików.
- Nie sprawdzałem `ruff format --check`. Ostatni run CI na PR: success (46290086694); nie zweryfikowałem, że dotyczy dokładnie `a304f51`.

## Ustalenia, od najpoważniejszych

**REV-16 · major · `backend/src/ragger/api/ingest.py:121-141` (`event_stream`) — wyścig snapshot/subskrypcja, strumień może nigdy się nie zakończyć**
- Problem: snapshot jest czytany z SQLite w handlerze, a `hub.subscribe` dzieje się dopiero po `yield` snapshotu. Zmiany opublikowane między tymi dwoma momentami giną. Nie ma ponownego odczytu stanu po subskrypcji.
- Scenariusz (odtworzony): stream otwarty na jobie `queued`, odebrany snapshot. Job przechodzi na `completed` i `publish` idzie do zera subskrybentów. Kolejne `anext` zwraca tylko `: heartbeat` w nieskończoność, bez terminala i bez EOF. Klient (UI-12) wisi na zawsze. Kontrakt wymaga "terminal raz i EOF".
- Poprawka: najpierw `subscribe`, potem `get_job` i wysłanie snapshotu, potem pętla. Jeśli snapshot jest terminalny, wyślij go i zakończ. Pomiń z kolejki aktualizacje starsze od snapshotu (`updated_at`). Dodaj test z wymuszonym przejściem stanu w tej luce.
- Waga: major (wysoki wpływ: wisząca strumień; prawdopodobieństwo średnie, bo job kończy się przy otwieraniu streamu).

**REV-17 · major · `backend/src/ragger/ingest/chunking.py:337-343` (`_page_span`) — `page` chunka wielostronicowego to strona KOŃCOWA**
- Problem: po REV-10 kursor jest monotoniczny, więc `hits` są niemalejące i `page = hits[-1]` równa się `max`. Wynik: `page == page_end`. Przed poprawką było `min`, teraz stronę początkową gubi `hits[-1]`.
- Scenariusz (odtworzony): strony 3 i 4, chunk obejmuje obie. Wynik `page=4, page_end=4`. Powinno być `page=3, page_end=4`. Cytat prowadzi do strony 4 i traci stronę 3, a `page_end` jest bezużyteczny. Dotyczy każdego tekstu przechodzącego między stronami, czyli rdzenia cytowania.
- Poprawka: `page = hits[0]` (pierwsze dopasowanie), `page_end = hits[-1] if hits[-1] > hits[0] else None`, kursor dalej `hits[-1]`.
- Test: `test_repeated_line_uses_monotonic_page_cursor` sprawdza tylko powtarzalną linię, nie chunk przecinający strony. Dodaj taki przypadek. Wpis REV-10 w `review-decisions.md` ("verified") jest więc zawyżony.
- Waga: major (REV-10 nie jest faktycznie zamknięte).

**REV-18 · major · `backend/src/ragger/app_state.py:35-46`, `main.py:22-30`, `ingest/worker.py` — restart zostawia joby w limbo; completed bez danych**
- Problem: kolejka jest w pamięci, a start nie wznawia ani nie kończy jobów `queued/parsing/chunking/indexing`. Po restarcie job zostaje w stanie pośrednim na zawsze (SSE też będzie wisiał), a `error_code="interrupted"` istnieje tylko dla wyjątku w pętli. Do tego `MemoryChunkIndexer` ginie przy restarcie, więc job `completed` zwraca z `/chunks` 200 z pustą listą (`chunks_for_document` zwraca `[]` także dla indeksera bez `chunks`).
- Scenariusz: upload, restart kontenera w trakcie parsowania. Użytkownik widzi `parsing` bez końca. Albo po restarcie `completed` z `chunks_count=5` i pusta lista.
- Poprawka: przy starcie oznacz niezakończone joby jako `failed/interrupted` (albo wznów kolejkę) i opisz w `progress.md`, że `completed` w R0 jest ważne tylko do restartu. `chunks_for_document` niech zwróci jawny błąd (np. 409/503) zamiast `[]`, gdy indeks nie ma danych dokumentu.
- Waga: major wobec "utrata joba" z tabeli ryzyk r0-contracts (wpływ wysoki, prawdopodobieństwo niskie). Do decyzji właściciela, czy to blocker R0, czy zaakceptowane ryzyko. Wymaga jawnej dyspozycji.

**REV-19 · minor · `ingest/docling.py` + `ingest/worker.py:96-103` — każdy wyjątek ingestu to `parse_failed`**
- Problem: `except Exception` kryje brak Doclinga, brak modeli i błędy programistyczne pod tym samym kodem co uszkodzony PDF. W moim uruchomieniu bez Doclinga wszystkie pliki skończyły jako `failed/parse_failed`.
- Test "uszkodzony PDF → failed" (`test_corrupt_pdf_job_failed_not_missing`) używa stuba rzucającego `ValueError`. Dowodzi ścieżki workera, nie zachowania na prawdziwym uszkodzonym PDF. Prawdziwy test na uszkodzonym pliku w CI `backend-ingest` jest brakującym dowodem.
- Poprawka: loguj typ wyjątku (bez treści), rozróżnij `parse_failed` od `ingest_unavailable`, dodaj test z realnym uszkodzonym PDF (`%PDF-1.4` + śmieci) w jobie z Doclingiem.

**REV-20 · minor · `api/ingest.py:97-115` — zapis pliku przed transakcją, niespójność przy awarii**
- `write_pdf` jest przed `queue_document`. Gdy INSERT padnie (albo `enqueue` rzuci), zostaje osierocony plik, a wcześniejsze pliki paczki są już zakolejkowane i klient dostaje 500 bez `batch_id`. Przy sprzątaniu w razie wyjątku usuń plik i zwróć odpowiedź per plik (rejected/`storage_error`), żeby nie psuć paczki. Kontrakt: "błąd pliku nie odrzuca reszty".
- Całe pliki są czytane do pamięci (`await file.read()`) — zgodne z D-95 (bez limitu), ale warto zapisać jako znane ograniczenie.

**REV-21 · minor · kontrakt błędów**
- Brak `event: error` w SSE (kontrakt: "Błąd po starcie: event error, data Error i EOF"). Wyjątek w generatorze (np. SQLite) zrywa połączenie bez ramki błędu. Dodaj `try/except` w `event_stream` z bezpiecznym `ErrorBody`.
- Błędny multipart zwraca `{"detail":"Invalid multipart data."}` (400), czyli nie kształt `Error {error, detail}`. Handler jest zarejestrowany tylko dla `fastapi.HTTPException`, a nie `starlette.exceptions.HTTPException`.
- `validation_exception_handler` oddaje `json.dumps(exc.errors())` z polem `input` (echo danych użytkownika) i ryzykiem `TypeError` (500) przy niedającym się zserializować `ctx`. Użyj stałego, bezpiecznego `detail` (np. lista `loc`+`type`).

**REV-22 · minor · `db/store.py` — współbieżność i atomowość**
- Jedno połączenie z `check_same_thread=False` jest używane z pętli zdarzeń (worker, upload) i z wątków FastAPI (`def get_job`, `list_document_chunks`). `_run_tx` robi `rollback()` na wspólnym połączeniu, więc rollback jednego wątku może przerwać cudzą transakcję. Dodaj `threading.Lock` wokół store albo przejdź na `async def` dla tych tras (R0, jeden użytkownik, więc ryzyko niskie).
- `update_job` czyta `current` poza transakcją i nie pilnuje przejść (np. `completed → parsing`). Stan końcowy może być nadpisany. Niski wpływ w R0 (jeden worker).
- `job_doc_path`: `str(resolved).startswith(str(base))` pasuje do `/data2`, gdy base to `/data`. Użyj `resolved.is_relative_to(base)`. Obrona jest dodatkowa (schema CHECK blokuje `..` i `/`), więc minor.

**REV-23 · nit · nazwy plików**
- `".."` jest przyjęte jako `filename`/`title` (queued). Nie ma path traversal: ścieżką zapisu jest zawsze `<uuid>.pdf` (`pdf_storage_path` + sprawdzenie `parent`), nazwa to etykieta. Zalecam odrzucić `.`/`..` dla czystości. `"x.pdf" → title "x"`, `"a\\b.pdf" → "b.pdf"`, `"../../etc/x.pdf" → "x.pdf"` (sprawdzone). Pusta nazwa po basename (`"dir/"`) daje rejected z `filename: ""`.

## Odpowiedzi na pytania z zadania
- **Path traversal i nazwy plików:** bezpieczne. Zapis tylko do `pdfs/<uuid>.pdf` z kontrolą `parent`, `storage_key` w schemacie z CHECK, nazwa tylko etykieta. Pozostaje REV-22 (prefiks) i REV-23.
- **Zgodność SSE z kontraktem:** snapshot tak, heartbeat jako komentarz tak. Terminal raz i EOF: złamane przez wyścig (REV-16). Brak `event: error` (REV-21). Wycieku wyjątków w SSE nie ma, ale tylko dlatego, że nie ma obsługi wyjątków.
- **Worker poza event loop:** tak, parsowanie przez `asyncio.to_thread`. Chunking i indeksowanie działają w pętli, w R0 akceptowalne (czysta funkcja, indeks w pamięci). Wątek Doclinga nie daje się anulować przy `stop()` (znane).
- **Transakcje SQLite i FK:** `queue_document` wstawia dokument i job w jednej transakcji, `PRAGMA foreign_keys=ON`, `ON DELETE RESTRICT`. Dobrze. Zastrzeżenia w REV-22.
- **Idempotentny retry bez duplikatów:** `chunk_id` jest deterministyczny (uuid5), `MemoryChunkIndexer` robi upsert po ID, test `test_index_retry_is_idempotent` to potwierdza na ręcznie zbudowanym chunku. Nie ma jednak ścieżki retry joba ani re-ingestu tego samego dokumentu (zgodnie z kontraktem R0 "każdy upload to nowy doc_id"), więc ING-05 "idempotentny re-ingest" jest spełniony tylko na poziomie indeksera. Roadmapa mówi to uczciwie ("usuwanie poza zakresem R0").
- **Uszkodzony PDF → failed:** ścieżka workera działa (REV-19: dowód tylko ze stubem).
- **404 vs 409 dla chunków:** zgodne. Nieistniejący lub cudzy dokument 404, niegotowy lub `failed` 409 `document_not_ready`. Test pokrywa 404 i 409 przed ukończeniem, nie pokrywa 409 dla `failed`.

## Stan REV-09…15

| ID | Stan | Uwagi |
|---|---|---|
| REV-09 | Zamknięte | Dopasowanie po `ordinal`, jawny `ChunkingError(table_markdown_mismatch)`, bez fallbacku, bez filtra. Test mismatch jest. |
| REV-10 | **Nie zamknięte** | Powtarzalna linia obsłużona, ale chunk wielostronicowy dostaje stronę końcową (REV-17). |
| REV-11 | Zamknięte częściowo | `page_end` tabeli z `prov`; wszystkie kawałki tabeli dostają to samo `page/page_end` (zaakceptowane jako ograniczenie, brak wpisu w dokumentacji). Brak strony → 1 po cichu. |
| REV-12 | Zamknięte | `test_chunking_unit.py` w jobie `backend-ingest`, bez korpusu. Jakość: patrz REV-17 (brak testu dla przecięcia stron). |
| REV-13 | Zamknięte | `empty_text_layer`, tytuł jawny nie zjada H1, `_sanitize_title`. `ChunkingError` mapowany w workerze. |
| REV-14 | Zaakceptowane | Dyspozycja "lesson" poprawna, o ile `progress.md` faktycznie to opisuje (nie znalazłem wpisu D-78 w `r0-ingest-ing01-ing05/progress.md`; sprawdź). |
| REV-15 | Zamknięte | `docker build` 3.76GB zapisany w dyspozycjach. Nie powtarzałem. |

## Zgodność z procesem
- `reviews/review-decisions.md` (korzeń repo) ma wpisy REV-09..15 jako "verified", w tym REV-10, które jest otwarte (REV-17). Wpis wymaga korekty.
- Brak własnego `reviews/implementation-review.md` dla tej zmiany w zakresie `r0-ingest-ing01-ing05` poza krótkim plikiem autora. To jest ten sam autor. Niniejszy plik jest jedynym niezależnym przeglądem.
- Wszystkie nowe ustalenia (REV-16..23) wymagają dyspozycji w `review-decisions.md` przed archiwizacją. Nie zapisywałem go, zgodnie z zadaniem.
- Testowanie: brak testów dla ścieżek HIGH z tabeli ryzyk (wyścig SSE, restart, `failed → 409`, realny uszkodzony PDF). Abuse: brak testu nazw plików (`../`, `\`, `..`), mimo że to wskazany scenariusz.

## Wymagane przed zatwierdzeniem
1. REV-16 (wyścig SSE) i REV-17 (`page` wielostronicowy) z testami.
2. REV-18: poprawka albo jawna dyspozycja właściciela (accepted risk z triggerem).
3. REV-19..23: dyspozycje; REV-21 (`event: error`, kształt 400) zalecany teraz, bo to kontrakt.
4. Korekta wpisu REV-10 w `review-decisions.md`.
