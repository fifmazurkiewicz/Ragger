# Weryfikacja poprawek UI-12 (commit 0ddd4d4; HEAD origin/feat/r0-ui = e65090e)

Weryfikator: osobna sesja AI (ta sama, która zrobiła independent-review; nie autor poprawek). Tylko odczyt kodu. Testy w tymczasowym worktree `/private/tmp/rg-ui` (już usunięty).
Uruchomione: `npm ci`, `npm test` (4 pliki, 32/32), `typecheck`, `lint`, `format:check`: wszystko zielone.
Nie uruchomiono: build prod, Playwright, prawdziwy backend, prawdziwy `EventSource`, czytnik ekranu. Graft MCP niedostępny (CONNECTION_CLOSED).

## Werdykt: approve warunkowo

Blocker REV-01 zamknięty. Pozostałe REV zamknięte w kodzie. Są 4 luki (testowe i jedna behawioralna), które nie blokują merge, ale `Status: verified` w `review-decisions.md` jest dla REV-01/04/11/13 za mocne.

| REV | Wynik | Dowód |
|---|---|---|
| 01 blocker | Zamknięty (uwaga o teście) | `vite.config.ts:7` opt-in `=== "1"`; `docker-compose.yml:34` `VITE_MOCK_API: "0"`; `App.tsx:37,155,456-461` baner „Dane przykładowe (mock)"; `client.ts` mock = `X-Mock` lub `trace_id` z `mock_`; `mockApiPlugin.ts:104,119` ustawia oba; testy `App.test.tsx:206`, `client.test.ts:231`. Uwaga: `vite.config.test.ts` testuje kopię funkcji wklejoną do testu, nie `vite.config.ts`, więc nie wykryje regresji konfiguracji. Realne zabezpieczenie to compose + baner. |
| 02 | Zamknięty (bez limitu prób) | `client.ts` `onStreamErrorEvent`: `MessageEvent` → onError + `close`; `CLOSED` → błąd wiersza + `close`; `CONNECTING` → `onReconnecting`. Błąd per wiersz (`streamError`), `clearSub` w `App.tsx:259-263`. Testy `client.test.ts:128,151,165,175`, `App.test.tsx:363`. Brak limitu prób lub czasu przy `CONNECTING` (recenzja proponowała poddanie się po N próbach). Przy trwale niedostępnym serwerze wiersz wisi na „Łączenie ponowne…". |
| 03 | Zamknięty | `selectDocument` ładuje chunki tylko dla `completed` (`App.tsx:238-254`); auto-wybór tylko gdy `activeDocId===null`; `requestId` + `AbortController` w `loadChunks` (`:195-236`); 409 jako status (`chunksPendingIngest`). Testy `App.test.tsx:272` (brak „jeszcze gotowy", `:359`), `client.test.ts:186`. Brak testu wyścigu dwóch dokumentów (guard jest, dowodu nie ma). Drobne: efekt uboczny `loadChunks` wewnątrz updatera `setActiveDocId` (`:281-286`), niczysty (StrictMode wywoła 2×; abort to łagodzi). |
| 04 | Zamknięty w kodzie, bez testu | Checkbox „Szukaj tylko w:" domyślnie wyłączony, widoczny tylko dla ukończonego aktywnego dokumentu (`App.tsx:608-625`). Żaden test nie sprawdza `scope`/`doc_ids` w ciele żądania (`App.test.tsx:121-126` sprawdza tylko `top_k` i `include_stages`). |
| 05 | Zamknięty | `<label htmlFor={searchInputId}>` `App.tsx:582`, input `:591`. |
| 06 | Zamknięty | `IngestStatusPanel` `App.tsx:765-830`: status, `progressbar` z `aria-label` i alert w `div aria-live`; „Pokaż chunki" to osobny `<button>` tylko dla `completed`. Test `App.test.tsx:418` (failed / index_unavailable). |
| 07 | Zamknięty (tylko z kodu) | `peer` + `peer-focus-visible:outline` (`:503,511`); `focus-visible:ring-slate-500` (`:593`); `motion-reduce:transition-none` (`:792`); `sr-only aria-live` na wyniki (`:627`); `slate-400` na ścieżce usunięty. Brak audytu kontrastu i testu. |
| 08 | Zamknięty | `describeSearchHttpError` + `formatStreamApiError` z `trace_id`, `parseJsonFrame` → „Nieprawidłowa ramka strumienia", `message`/`degraded` w UI (`App.tsx:411-418,632-640`), klucz po indeksie (`:644`). Testy `App.test.tsx:148,181`, `client.test.ts:16-30,208,256`. Brak testu 403/406/429. |
| 09 | Zamknięty | `sse.ts`: CRLF, join `data:`, flush EOF, zdjęcie jednej spacji, komentarze. Testy `sse.test.ts:38,45,51,58`. |
| 10 | Zamknięty | `fetchHealth(signal)` w `client.ts`, wywołanie z `controller.signal` w `App.tsx`. Testy health w `App.test.tsx`. |
| 11 | Zamknięty (bez testu) | Reset inputu w `finally` (`App.tsx:372`), unsub poprzednich jobów (`:320-322`), klucz `rejected-${index}-…` (`:535`). Brak testu wielokrotnego uploadu / tej samej nazwy. |
| 12 | Zamknięty | `PlainText` = `<p className=… whitespace-pre-wrap>{text}</p>` (`App.tsx:108-118`); test XSS `App.test.tsx:239` (`img`/`script` null). |
| 13 | Częściowo | 32 testy pokrywają: upload 202 (queued+rejected), 422, SSE completed/error/CLOSED/CONNECTING, 409, search error-frame / brak result / nagłówek mock, abstain/degraded, 404, XSS, parser. Brakuje: `scope` w żądaniu, anulowanie poprzedniego search (AbortError), wyścig chunków, wielokrotny upload, 403/406/429, „Załaduj więcej"/`next_offset`, test realnej konfiguracji mocka. |
| 14 | Skip zaakceptowany | Decyzja właściciela w `review-decisions.md` z wyzwalaczem ponownej oceny; README i roadmap zaktualizowane. Diagramu nie oceniam. |

## Do domknięcia (bez blokady merge)
1. Test `scope`/`doc_ids` w ciele `/v1/search` (checkbox on/off): REV-04/13.
2. Zastąpić `vite.config.test.ts` testem odczytującego realną konfigurację (`vite.config.ts`, `docker-compose.yml`): REV-01.
3. Limit prób lub timeout przy `CONNECTING` w `watchJobEvents`: REV-02.
4. Przenieść `loadChunks` poza updater `setActiveDocId`; dodać test wyścigu chunków: REV-03.
5. W `review-decisions.md` zmienić `Status: verified` dla REV-01/04/11/13 na „fixed, verification gap" albo dopisać lukę.