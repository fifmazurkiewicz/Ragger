# Niezależny implementation-review: UI-12 (PR #5, `origin/feat/r0-ui`)

- Zakres: zmiany frontendu `fe7faeb..origin/feat/r0-ui` (`frontend/**`, wpis UI-12 w `docs/roadmap.md`). Merge `feat/r0-ingest` pominięty.
- Kontekst: `docs/api/ingest.openapi.yaml`, `docs/api/search.openapi.yaml`, `docs/r0-contracts.md` (z brancha PR), `docs/testing-strategy.md`.
- Recenzent: osobna sesja AI, bez edycji kodu autora. To jest niezależny przegląd, a nie druga runda tej samej sesji.
- Uruchomione w tymczasowym worktree (już usunięty): `typecheck`, `lint`, `format:check` i `vitest run` przechodzą (8/8 testów). Build produkcyjny, Playwright, prawdziwy backend, prawdziwy `EventSource` i czytnik ekranu **nie** były uruchamiane, to luka weryfikacji.
- Graft MCP: nie połączył się (CONNECTION_CLOSED). Użyto celowanych odczytów plików; nie ma analizy wpływu z grafu.

## Werdykt: **revise**

Zielone checki dowodzą tylko ścieżki szczęśliwej wyszukiwania i parsera SSE. Cały upload, SSE ingestu, 409 i błąd po HTTP 200 nie mają żadnego testu. Przy tym są realne wady w obsłudze `EventSource` (pętla ponownych połączeń), przeciek mocka do stosu docker-compose i braki dostępności (brak etykiety pola wyszukiwania, `role="alert"` wewnątrz `<button>`).

## Ustalenia

### REV-01 (blocker): mock search domyślnie włączony także w docker-compose; wyniki z mocka wyglądają jak prawdziwe
- `frontend/vite.config.ts:7`: `useMockApi = process.env.VITE_MOCK_API !== "0"`. `frontend/Dockerfile` uruchamia `npm run dev`, a `docker-compose.yml` nie ustawia `VITE_MOCK_API`. Stos z backendem w compose ma więc zawsze mock search.
- Scenariusz: użytkownik wgrywa PDF, ingest działa naprawdę, pyta o treść dokumentu i dostaje na sztywno wpisane fragmenty „TOiP PKO BP (mock)". Mock ignoruje `scope` i wgrany dokument (`mockApiPlugin.ts` `DEMO_CHUNKS`). W UI nie ma żadnego sygnału, że to dane testowe. Dla narzędzia, którego wartością jest wiarygodne cytowanie, to wprowadzanie w błąd.
- Poprawka: mock domyślnie wyłączony (opt-in `VITE_MOCK_API=1`). W compose jawnie `VITE_MOCK_API=0`. Gdy mock działa, UI pokazuje trwały baner „Dane przykładowe (mock)", np. przez nagłówek `X-Mock: 1` albo `trace_id` z prefiksem. Do czasu API-11 `/v1/search` bez mocka daje 404/5xx, więc UI musi to czytelnie pokazać (patrz REV-08). Alternatywa: zostawić mock, ale zmienić tekst UI i roadmapę na „search = mock do API-11" oraz dodać baner.

### REV-02 (major): `EventSource` łączy się ponownie po EOF i po `event: error`, a błędy połączenia są niewidoczne
- `frontend/src/api/client.ts:83-100` (`watchJobEvents`), `App.tsx:181-207`.
- Kontrakt: po terminalu `completed/failed` serwer wysyła EOF. Po błędzie po starcie jest `event: error` + EOF. Natywny `EventSource` po EOF zawsze łączy się ponownie.
  1. Terminal jest obsłużony (callback zamyka źródło), ale **`event: error` (ramka kontraktowa) tylko wywołuje `onError`**. Źródło nie jest zamykane, więc po EOF przeglądarka łączy się ponownie, dostaje snapshot, a potem prawdopodobnie ten sam błąd. Pętla co kilka sekund, a każde przejście ustawia globalny `uploadError`.
  2. Błąd sieci lub HTTP 404/422 na `/events` to zwykły `Event`, nie `MessageEvent`. Obsługa `onStreamErrorEvent` robi wtedy `return` (`client.ts:90`), więc UI nie dostaje nic. Wiersz zostaje na „Łączenie SSE…" bez końca. 404 (niedostępny job) zamyka `EventSource` na stałe (`readyState=CLOSED`), a mapa `jobUnsubRef` nadal go trzyma.
  3. Natywny `error` łączy dwa różne zdarzenia pod jedną nazwą. Rozróżnienie po `instanceof MessageEvent` działa, ale jest kruche i nie ma testu.
- Poprawka: w `onStreamErrorEvent` dla `MessageEvent` zamknąć źródło i oznaczyć wiersz jako błąd. Dla zwykłego `Event` z `readyState === CLOSED` pokazać błąd na wierszu (z `job_id`). Przy `CONNECTING` pokazać „Łączenie ponowne…" i po N próbach lub czasie poddać się z komunikatem. Błąd strumienia przypisać do wiersza, nie do jednego globalnego `uploadError`. Test: atrapa `EventSource` sprawdzająca zamknięcie po terminalu, po `error` i po CLOSED.

### REV-03 (major): wyścig i „skakanie" aktywnego dokumentu oraz niezawodnie czerwony błąd 409 po każdym uploadzie
- `App.tsx:170-179, 194-196, 250-253`.
  1. Po uploadzie `selectDocument(firstQueued.doc_id)` od razu woła `GET /chunks` dla jeszcze nieukończonego dokumentu. Kontrakt mówi wprost: 409 `document_not_ready`. Efekt: po **każdym** udanym uploadzie użytkownik widzi czerwony `role="alert"` „Dokument nie jest jeszcze gotowy". 409 to oczekiwany stan, nie błąd.
  2. Przy wielu plikach każde `completed` wywołuje `selectDocument`, więc aktywny dokument zmienia się bez udziału użytkownika. Odpowiedzi `loadChunks` nie mają zabezpieczenia przed starą odpowiedzią (brak licznika żądania ani `AbortController`). Wolniejsza odpowiedź dla dokumentu A może nadpisać `chunks` dokumentu B przy `activeDocId=B` (pomyłka źródła, a nie tylko kosmetyka). Dotyczy też „Załaduj więcej" po zmianie dokumentu.
  3. Gdy pierwszy wybrany dokument zakończy się `failed`, `activeDocId` zostaje na nim.
- Poprawka: nie ładować chunków przed `completed`. Dla `queued…indexing` pokazać stan „Przetwarzanie…" bez wołania API (albo traktować 409 jako stan informacyjny `role="status"`). Wybór dokumentu po `completed` tylko, gdy nic nie jest wybrane. Dodać `AbortController` albo porównanie `docId` z aktualnym w `loadChunks` przed `setState`.

### REV-04 (major): wyszukiwanie jest po cichu zawężone do ostatnio wybranego dokumentu
- `App.tsx:277-280`: `scope: activeDocId ? { doc_ids: [activeDocId] } : undefined`. UI nigdzie nie mówi, że pytanie dotyczy jednego dokumentu, i nie da się tego wyłączyć.
- Scenariusz: użytkownik wgrał trzy PDF-y, ostatnio ukończył się dokument B, więc pytanie o A zwraca „Brak trafień" lub niepowiązane fragmenty. Użytkownik wnioskuje, że A nie zawiera odpowiedzi. Gdy aktywny dokument jest `failed` lub niedostępny, search idzie ze scope na nieistniejący dokument.
- Poprawka: jawny przełącznik „Szukaj tylko w: <nazwa pliku> / we wszystkich", domyślnie wszystkie. Nie ustawiać scope dla `failed`.

### REV-05 (major, a11y): pole wyszukiwania bez etykiety
- `App.tsx:417-423`: `searchInputId` jest generowany, ale nie ma `<label htmlFor>` ani `aria-label`. WCAG 1.3.1, 3.3.2, 4.1.2. Placeholder też brak.
- Poprawka: widoczny `<label>` „Pytanie" (nagłówek sekcji to `h2`, nie etykieta pola).

### REV-06 (major, a11y): `role="alert"`, `progressbar` i status wewnątrz `<button>`
- `App.tsx:563-608` (`IngestStatusPanel`): cały panel (nazwa pliku, `role="progressbar"`, `role="alert"` z `error_code`) jest zawartością `<button>`. Dzieci przycisku są prezentacyjne dla technologii asystujących, więc pasek postępu i alert błędu nie są ogłaszane. Dodatkowo przycisk jest `disabled` dopóki nie `completed`, więc dla `failed` cała treść jest w nieaktywnym przycisku. Użytkownik czytnika ekranu nie dowie się, że ingest się nie udał. WCAG 4.1.2, 4.1.3.
- Pozostałe w tym samym komponencie: `progressbar` nie ma nazwy (`aria-label`, WCAG 4.1.2). Zmiany statusu (`queued`→`completed`) nie mają regionu `aria-live`. Wiersz „Łączenie SSE…" jest jedynym `role="status"`.
- Poprawka: rozdzielić na `<div>` ze statusem i osobny `<button>` „Pokaż chunki" dla `completed`. Pasek dostać `aria-label={"Postęp: "+filename}` (lub użyć `<progress>`). Jeden wspólny `aria-live="polite"` dla zmian stanu ingestu. Błąd `failed` jako zwykły tekst w `role="status"` lub `role="alert"` poza przyciskiem.

### REV-07 (minor, a11y): fokus i kontrast
- `App.tsx:352-360`: `<input type="file" class="sr-only">` + `<label>`: po wejściu klawiaturą (Tab) nie ma widocznego fokusa na etykiecie (brak `has-[:focus-visible]:`/`peer`). WCAG 2.4.7.
- `App.tsx:422`: `focus:outline-none … focus:ring-slate-200`: pierścień slate-200 na białym ma kontrast ok. 1,2:1 (< 3:1, WCAG 1.4.11). Pozostaje `border-slate-500`, więc minimum jest spełnione, ale zaleca się `focus-visible:ring-slate-500`.
- `App.tsx:516`: `text-slate-400` (`chunk.path`) ma kontrast ok. 2,6:1 na białym (< 4,5:1, WCAG 1.4.3).
- `App.tsx:584`: `transition-[width]` bez `motion-reduce:transition-none` (wymóg AGENTS: obsługa reduced-motion).
- Wyniki wyszukiwania i abstain nie są ogłaszane (tylko „Odbieranie strumienia…").
- Poprawka: poprawić klasy Tailwind, bez nowych zależności.

### REV-08 (major): niepełna obsługa `SearchResponse` i błędów wyszukiwania względem kontraktu
- `App.tsx:457-461`, `client.ts:165-178`.
  1. `abstain=true` z `message` (clarify/refuse, kontrakt `message` „Komunikat dla clarify/refuse") pokazuje tylko ogólne „Brak trafień (abstain)". Komunikat i `query_class` są odrzucane. Użytkownik nie dowie się, że router prosi o doprecyzowanie.
  2. `degraded` (np. `embedding_unavailable`: kontrakt R0 mówi, że wtedy kNN jest puste, a BM25/RRF działa) nie jest nigdzie pokazane. Użytkownik widzi wyniki bez wiedzy, że ranking jest uboższy. Zasada wizji „nie udawać pewności" nie jest spełniona.
  3. Błąd po HTTP 200 (`event: error`) jest rzucony jako `HttpError(status=200)`. Tekst błędu działa, ale `JSON.parse` w ramce `stage/result/error` nie jest opakowane: uszkodzona ramka to surowy `SyntaxError: Unexpected token…` w UI. Brak `trace_id` w komunikacie błędu (kontrakt `Error.trace_id`), więc nie da się powiązać błędu z logiem.
  4. Statusy 403/406/429/503 pokazują surowe `detail` bez rozróżnienia. 404/405 (brak trasy do API-11, gdy mock wyłączony) pokazuje „HTTP 404". Brak czytelnego „Wyszukiwanie niedostępne do czasu API-11".
  5. `key={`${s.stage}-${s.elapsed_ms}`}` (`App.tsx:446`) może się powtórzyć; indeks wystarczy.
- Poprawka: pokazać `message`, listę `degraded` (po polsku) i `trace_id` w błędach. Opakować parse ramek i zgłaszać „Nieprawidłowa ramka strumienia".

### REV-09 (minor): parser SSE nie jest zgodny ze specyfikacją w kilku przypadkach brzegowych
- `frontend/src/api/sse.ts`.
  - Rozdzielanie tylko po `\n\n`. CRLF (`\r\n\r\n`), dozwolone przez specyfikację SSE, daje jedną nieskończoną ramkę. Kontrakt mówi LF, więc to hardening, nie błąd kontraktu (serwer FastAPI/proxy może jednak normalizować).
  - `data:` nadpisuje zamiast łączyć wiele linii `data:` (`\n`). Przy JSON w jednej linii działa.
  - Końcowa ramka bez terminatora na EOF jest gubiona. Kontrakt wymaga `\n\n`, więc akceptowalne, ale `!result` daje wtedy mylący komunikat.
  - `data.slice(5).trim()` ucina spację także wewnątrz danych. Spec zdejmuje jedną.
- Poprawka: normalizować `\r\n`→`\n`, łączyć `data:`, flush na EOF. Każdy punkt z testem.

### REV-10 (minor): `fetchHealth` nie ma timeoutu mimo kodu, który go sugeruje
- `App.tsx:123-143`: tworzony jest `AbortController` i timeout 5 s, ale `controller.signal` nigdy nie jest przekazany do `fetchHealth()` (`client.ts:46` nie przyjmuje sygnału). Zawieszone `/health` zostawia „Sprawdzanie backendu…" na zawsze. Martwy kod udaje zabezpieczenie.
- Poprawka: `fetchHealth(signal)` i przekazać sygnał albo usunąć kod.

### REV-11 (minor): formularz uploadu
- `App.tsx:352-360`: `<input type="file">` nie jest zerowany po wyborze (`e.target.value = ""`). Ponowny wybór tego samego pliku (np. po `rejected` lub po poprawce) nie wywołuje `onChange`.
- `App.tsx:249`: `setUploadRows(rows)` zastępuje listę, a stare subskrypcje SSE poprzedniego uploadu działają dalej i mogą wywołać `selectDocument`/`setUploadError` dla wierszy, których już nie ma.
- `App.tsx:380`: `key` dla `rejected` to `filename`; dwa odrzucone pliki o tej samej nazwie dają duplikat klucza.
- Brak walidacji po stronie klienta nie jest błędem (kontrakt: serwer odrzuca i zwraca `rejected`), ale 400/422 z całego żądania (przed streamem) pokazuje tylko `detail` w globalnym `uploadError`. Dobrze, że 202 z samymi `rejected` jest obsłużone.
- Poprawka: czyścić input, zamykać stare subskrypcje przy nowej partii, klucz z indeksem.

### REV-12 (minor): `PlainText` jest zbędnie zawiły
- `App.tsx:84-96`: ustawianie `textContent` przez `useEffect` + `ref` daje to samo bezpieczeństwo co `<p>{text}</p>` w React (Reakt zawsze escapuje), a dodaje: pusty pierwszy render, efekt przy każdej zmianie, komponent do utrzymania. Bezpieczeństwo XSS jest tu zapewnione (brak `dangerouslySetInnerHTML` w całym diffie, `source.url` nie jest renderowany), ale uzasadnienie komponentu jest błędne.
- Brak `whitespace-pre-wrap`, więc tabele (`kind: "table"`) i akapity z PDF tracą układ.
- Poprawka: `<p className="… whitespace-pre-wrap">{text}</p>` i test XSS (patrz niżej).

### REV-13 (major): brak testów upload / SSE ingestu / 409 / błędów, więc „testy dowodzą" tylko ścieżki szczęśliwej
- `docs/r0-contracts.md` ocenia „UI nie kończy streamu albo myli ranki" na średni wpływ / wysokie prawdopodobieństwo. `docs/testing-strategy.md` wymaga wtedy testu głównej ścieżki i znanej awarii. Obecnie są 2 pliki testowe (8 testów): health ×6 oraz jeden test search happy path i jeden test parsera dwóch ramek.
- Brakuje (każdy w kategorii „wymagany"):
  1. Upload: 202 z `queued`, mieszane `queued`+`rejected`, same `rejected`, 400/422, wielokrotny upload.
  2. SSE ingestu (atrapa `EventSource`, bo jsdom go nie ma): snapshot → status → `completed`/`failed`, zamknięcie źródła po terminalu, `event: error`, CLOSED.
  3. Chunki: 200, `next_offset` i „Załaduj więcej", 409 `document_not_ready`, 404, pusta lista, wyścig dokumentów (REV-03).
  4. Search: błąd po HTTP 200 (`event: error`) bez `result`, EOF bez `result`, 403/406/429/503, `abstain` z `message`, `degraded`, anulowanie (AbortError) poprzedniego żądania.
  5. Parser SSE: ramka rozdzielona między porcje `read()`, komentarze/heartbeat (`: …`), CRLF, wiele `data:`.
  6. XSS: fragment i chunk z `<img src=x onerror=…>`/`<script>` wyświetlony jako tekst (`querySelector("img")` pusty).
  7. Mock: test (lub skrypt CI), że konfiguracja z `VITE_MOCK_API=0` nie ładuje wtyczki mocka i że domyślna konfiguracja compose go nie ładuje (REV-01).
- Dodatkowo istniejący test search nie sprawdza `scope`, `include_stages` ani `top_k` w ciele żądania (asercja dotyczy tylko nagłówków), więc kontrakt żądania nie jest chroniony.

### REV-14 (minor): dokumentacja i status
- `docs/roadmap.md` UI-12 „In progress" jest zgodne z faktem, że search jest mockiem i brak testów. Nie przenosić do Done przed REV-01..REV-06 i REV-13. README (`frontend/README.md`) poprawnie opisuje mocka, ale tytuł UI „wyszukiwanie (mock / SSE)" i brak banera (REV-01) rozjeżdżają dokumentację z tym, co widzi użytkownik.
- Brak diagramu/aktualizacji rejestru ryzyk po zmianie przepływu danych UI → API (AGENTS: diagram przy istotnej zmianie przepływu). Niewielka zmiana, więc do decyzji autora; wystarczy wzmianka w planie, że `docs/architecture/r0-target.html` pokrywa ten przepływ.

## Zgodność z zadaniem i kontraktami (podsumowanie)

| Obszar | Ocena |
|---|---|
| Ingest upload `files[]`, 202 + `queued`/`rejected`, `rejected` per plik | Zgodne |
| Job SSE: `EventSource`, `event: status`, terminal | Częściowo: terminal zamyka, `event: error` i błędy połączenia nie (REV-02) |
| Chunki: paginacja `offset/limit/next_offset`, 409 | Częściowo: 409 pokazany jako błąd, wyścigi (REV-03) |
| Search: `fetch` + parser `stage`/`result`, `Accept: text/event-stream` | Zgodne (happy path); parser ma luki (REV-09) |
| Błąd po 200 (`event: error`, bez `result`) | Zaimplementowane, bez testu (REV-08, REV-13) |
| `abstain`/`message`/`degraded` | Niezgodne z duchem kontraktu (REV-08) |
| XSS: treść PDF tylko jako tekst | Spełnione (REV-12 tylko o złożoności) |
| Mock nie przecieka do trybu z backendem | **Nie spełnione** (REV-01) |
| WCAG 2.2 AA w zakresie R0 | Nie spełnione (REV-05, REV-06, REV-07) |
| Testy upload/SSE | **Brak** (REV-13) |
| Brak sekretów, PII w logach, brak `dangerouslySetInnerHTML` | Spełnione |

## Wymagane przed approve
Blocker: REV-01. Major: REV-02, REV-03, REV-04, REV-05, REV-06, REV-08, REV-13. Minor (zalecane, mogą pójść jako Skip za zgodą właściciela z wyzwalaczem ponownej oceny): REV-07, REV-09..REV-12, REV-14.

Dyspozycja każdego ustalenia ma być zapisana w `reviews/review-decisions.md` autora (skill `review-decisions`); ten plik tego nie robi, bo recenzent nie edytuje plików autora poza tym raportem. Po poprawkach potrzebny ponowny przegląd diffu.
