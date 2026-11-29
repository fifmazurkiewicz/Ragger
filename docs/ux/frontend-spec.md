# Ragger — specyfikacja UX frontendu

Status: **szkic do akceptacji właściciela** (2026-11-29). Dokument, nie kod. Powstał z wkładów czterech ról
(frontend lead, UX researcher, UI designer, security/identity), zsyntezowanych w jedną strukturę. Ten sam szablon
dostaje drugi projekt (SimplyBot), więc numeracja rozdziałów jest stała.

Źródła: `docs/roadmap.md`, `docs/vision.md` (decyzje D-xx), `docs/quality-vision.md`, `docs/ingest-api.md`,
`docs/api/search.openapi.yaml`, `docs/adr/0001-stack-and-service-boundaries.md`, kod `frontend/` (main) i widok R0 z
`origin/feat/r0-ui` (UI-12, czytany przez `git show`, bez checkoutu). Graft był niedostępny, więc analiza opiera się na `rg` i `git show`.

Konwencja: **„propozycja”** = nie ma tego w docs, wymaga potwierdzenia. **Q-xx** = sprawa do decyzji właściciela w `docs/open-questions.md`.

---

## 1. Obecny stan i braki

| Gdzie | Co jest | Czego brakuje |
|---|---|---|
| `frontend/src/App.tsx` (main) | 46 linii: tylko `GET /health` ze statusem, timeout 5 s | wszystkiego poza health |
| `frontend/vite.config.ts` | proxy tylko `/health` | proxy `/v1` (jest na `feat/r0-ui`) |
| `frontend/src/style.css` | `@import "tailwindcss"` + tło/kolor ciała | tokenów semantycznych (ok/ostrzeżenie/odrzucony) |
| `frontend/package.json` | tylko `react`, `react-dom`; Tailwind 4, Vitest, RTL | routingu, klienta danych, wirtualizacji |
| `feat/r0-ui:frontend/src/App.tsx` (UI-12, 353 linie) | upload jednego PDF, polling joba co 800 ms, lista chunków, pytanie → fragmenty z pozycjami BM25/kNN/RRF, `trace_id` jako tekst, `role="alert"`, `role="progressbar"`, `min-h-11` | monolit na `useState`; SSE nieużyte; brak czasu/kosztu per etap, `degraded`, `abstain`, P(tak), anulowania zapytań; chunki bez wirtualizacji; upload tylko 1 plik |
| `feat/r0-ui:frontend/src/api/client.ts` | cienki `fetch` | `AbortSignal`, typowany `ApiError{error,detail,trace_id}` |
| `feat/r0-ui:frontend/src/api/types.ts` | typy przepisane ręcznie z OpenAPI | `drex`, `rerank`, `StageEvent`, `Error` |
| `feat/r0-ui:frontend/vite/mockApiPlugin.ts` | mock API jako middleware Vite | współdzielenie z testami |

**Wniosek.** Skarga właściciela jest zasadna. Dane do podglądu „pod spodem” w większości już są w kontrakcie
(`timings_ms`, `degraded`, `stages`, SSE `stage`, `trace_id`), ale UI ich nie pokazuje. Brakuje po stronie kontraktu:
koszt per etap, P(tak) Drex Max w `stages`, URL Langfuse (jest tylko `trace_id`), zdarzenia SSE ingestu, endpoint feedbacku 👍/👎.
To zadanie SH-13 (kontrakty) i Q-56.

Braki użytkowe wprost z prośby właściciela: (1) brak podglądu ingestu i lejka wyszukiwania, (2) brak logowania,
(3) brak podziału użytkowników, (4) brak katalogu dokumentów, (5) brak stanów pustych i błędów.

## 2. Persony i role

| Persona / rola | Cele | Bolączki dziś |
|---|---|---|
| **Admin** (właściciel) | zakłada użytkowników i grupy, resetuje hasła (D-03, D-18), widzi wszystko (D-29) | brak panelu (UI-04), grupy tylko z CLI (D-12) |
| **Członek grupy** | wrzuca PDF do „mojego katalogu” lub grupy (D-29, D-59), pyta, ufa cytatom | nie wie, czy ingest się udał ani czemu „nie wiem” |
| **Operator/QA jakości** (zwykle właściciel) | stroi próg Drex Max, porównuje chunkowanie (UI-10), buduje golden set (D-21) | brak widoku etapów, kosztów i fallbacków |
| **Deweloper SimplyBot** | integruje `/v1/search` z kluczem API (D-12) | nie widzi, co zwróci klucz ani jego zakresu |
| **Gość / lokalny właściciel (R0)** | oglądanie pokazówki bez logowania | w R0 brak kont; później brak publicznej rejestracji (D-01) |
| **Klucz API aplikacji** | tylko `X-API-Key`, bez UI | — |

### Macierz „kto co widzi i robi”

| Funkcja | Gość (R0) | Członek | Admin | Klucz API |
|---|---|---|---|---|
| Wyszukiwanie / odpowiedź | własne | własne + grup (`scope` zawęża) | wszystko | tylko grupy klucza |
| Upload | tak | do „mojego” i swoich grup | jak członek | tylko zakres `write` |
| Usuwanie dokumentu | własne | własne | wszystkie (D-29) | nie |
| Chunki i lejek etapów | tak | tylko dokumenty dostępne wg ACL | wszystkie | nie (tylko `results`, `sources`, `trace_id`, `abstain`) |
| Panel admina | brak | brak | użytkownicy, grupy, klucze | nie |
| Link do Langfuse | opcjonalnie | **Q-52** | tak | tylko `trace_id` |
| Prompty, koszty, ID modeli | **Q-52** | **Q-52** | tak | nie |

Zasada nadrzędna: **UI nie jest granicą bezpieczeństwa.** Zakres „pod spodem” ustala backend po filtrze ACL,
a UI pokazuje tylko to, co dostało. W R0 działa „tryb lokalny”: jeden właściciel, baner „tryb lokalny, bez uwierzytelniania”,
backend tylko na 127.0.0.1 (D-17).

## 3. Mapa ekranów i przepływy

### 3.1 Nawigacja i shell

Pozycje: **Szukaj** (playground, strona startowa) · **Czat** (R6) · **Dokumenty** (katalog, upload, kosz) ·
**Jakość** (benchmark) · **Admin** (tylko admin). Aktywna pozycja ma `aria-current="page"`.
Desktop ≥1024 px: lewy sidebar 224 px. Tablet: górny pasek z hamburgerem. Mobile <640 px: dolny tab-bar (Szukaj, Czat, Dokumenty, Więcej).
Trasy docelowe (propozycja): `/`, `/documents`, `/documents/:docId`, `/chat/:id`, `/admin`, `/login`, `/quality`.
Nawigację docelową ustalamy już przy UI-12, żeby nie przebudowywać układu dwóch kolumn z R0.

Baner `role="status"` w shellu: backend niedostępny, tryb lokalny, usługi (Qdrant, OpenRouter, Langfuse) z jawnym komunikatem o brakującym kluczu.

### 3.2 Wireframe’y

**Logowanie i zmiana hasła (UI-01)**
```
+------------------------------+  +------------------------------+
| Ragger                       |  | Zmień hasło                  |
| Zaloguj się                  |  | Obecne hasło   [__________]  |
| Login   [________________]   |  | Nowe hasło     [__________]  |
| Hasło   [________________]   |  |  min. 12 znaków   [pokaż]    |
| [ Zaloguj ]                  |  | Powtórz        [__________]  |
| ! Nieprawidłowy login/hasło  |  | [ Zapisz ]  [Anuluj]         |
| Nie pamiętasz hasła? Poproś  |  +------------------------------+
| administratora.              |
+------------------------------+
```
Brak linku „Załóż konto” (D-01). Błąd ogólny, bez zdradzania, co jest błędne.

**Katalog dokumentów (UI-07)**
```
Dokumenty  [Moje v][Grupa: wszystkie v] [Szukaj...]        [+ Wgraj]
[Aktywne] [Kosz (2)]
+-------------------------------------------------------------------+
| Nazwa            Miejsce      Status        Wer. Chunki  Data     |
| TOiP PKO BP.pdf  grupa:banki  * gotowy       v3   212    28.11    |
| Regulamin.pdf    moje         > ingest 60%   v1    -     29.11    |
| Umowa.pdf        moje         ! błąd [Ponów] v1    -     29.11    |
+-------------------------------------------------------------------+
Akcje wiersza: [Otwórz] [Zastąp nową wersją] [Do kosza]   (mobile: karty)
```

**Upload wielu PDF (UI-02)**
```
Wgraj dokumenty
+---------------------------------------------------+
| Przeciągnij PDF-y tutaj   lub   [Wybierz pliki]   |
+---------------------------------------------------+
Miejsce: (o) mój katalog   ( ) grupy: [ ]banki [ ]hr
Plik       Rozmiar  Status
a.pdf      2,1 MB   ##########  gotowy, 42 chunki
b.pdf      8,4 MB   ####......  Docling 40%
c.txt      -        ! to nie PDF            [Usuń]
[ Wgraj 2 pliki ]  [Anuluj]
```
Domyślnie „mój katalog”; przy grupie jawne potwierdzenie. Zawsze jest `<input type=file multiple>`; przeciąganie to skrót.

**Podgląd dokumentu i ingestu (UI-08)**
```
< Dokumenty / TOiP PKO BP.pdf     v3 [Historia v]      [Zastąp]
Ingest: [x]Upload [x]Docling [x]Chunkowanie [x]Embeddingi [x]Qdrant
        4,1 s     12,8 s     0,6 s          3,2 s        0,4 s   koszt 0,003 USD
+-- Chunki (212) --------------+-- Markdown (Docling) ------------+
| [typ v] [strona v]           | ## 4. Opłaty                     |
| #41 s.4 §Opłaty tabela 310tk | Wypłata z bankomatu...           |
| #42 s.4 §Opłaty tekst  188tk | ==[ chunk #42 podświetlony ]==   |
| #43 s.5 ...                  | ...                              |
+------------------------------+----------------------------------+
Wybrany #42: lematy: wyplata bankomat ...             [Szukaj podobnych]
```
Mobile: zakładki „Chunki | Markdown”. Podświetlenie to tło i obrys, nie sam kolor.

**Playground z lejkiem etapów (UI-03, UI-13)**
```
Pytanie [____________________________________________] [Szukaj]
Zakres: [grupy v]  top_k [5]            Trace: Langfuse -> (nowa karta)
Lejek (SSE)    kandydaci  czas     koszt
BM25   |||||||||| 30       41 ms    -
kNN    |||||||||| 30       (razem)  0,0001 USD
RRF    |||||||||| 42->30    3 ms    -
Drex   |||||.....  30->11 388 ms    0,004 USD   próg P(tak) >= 0,75
Cohere |||.......  11->5  210 ms    0,002 USD
LLM    (czat)
Razem 790 ms / budżet 2 s [=====.....]      ! Pominięto: rerank (tryb awaryjny)
Wyniki
#1 TOiP PKO BP, s.4  "Wypłata z bankomatu..."          Cohere 0,91
   BM25 #3 | kNN #1 | RRF #1 | P(tak) 0,97 | Cohere #1
-  s.9 odpadł na Drex: P(tak) 0,41 < 0,75   [pokaż odrzuconych]
[👍] [👎] [Dodaj do golden setu]
```
Pusty wynik: „Nie wiem: żaden fragment nie przeszedł progu P(tak) ≥ 0,75” + „Zobacz, dlaczego” (flow D).

**Czat (UI-09, R6)**
```
[+ Nowa] Rozmowy:        | Ty: ile kosztuje ATM za granicą?
 > ATM za granicą  [x]   | Ragger: Odpowiedź ze źródłami [1][2]
   Opłaty kart           |   Źródła: [1] TOiP s.4   [2] ...
                         |   Jak to znaleziono · 790 ms · 0,004 USD  [v]
                         |   [👍][👎]
                         | [Napisz pytanie...............] [Wyślij][Stop]
```

**Panel admina (UI-04)**
```
Admin: [Użytkownicy] [Grupy] [Klucze API]
Użytkownicy                                            [+ Dodaj]
Login       Rola   Grupy   Akcje
ala         user   banki   [Ustaw tymczasowe hasło] [Dezaktywuj]
Klucze API: Nazwa  Grupy  Zakres  Prefiks sk_ab12…  Ostatnio  [Unieważnij]
Nowy klucz pokazany RAZ: [__readonly__] [Kopiuj]  (nie do odzyskania)
```
Reset hasła, unieważnienie klucza i usunięcie członka wymagają `ConfirmDialog`; usunięcie członka pokazuje, do ilu dokumentów traci dostęp.

**Jakość / benchmark (UI-06)**
```
Ostatni werdykt: * PASS (golden-v1, 100)  run 29.11   [Langfuse ->]
Etap    hit@1 hit@5 recall@10  MRR  nDCG@10  vs poprz.
BM25    0,52  0,71  0,80       0,60 0,65     -
RRF     0,58  0,80  0,88       0,67 0,72     +0,02
Drex    ...                                  -0,01 !
Case'y z regresją: ID | etap, gdzie wypadł | [Otwórz w playgroundzie]
```
Zawsze towarzyszy tabela tekstowa (wykres nie jest jedynym nośnikiem).

### 3.3 Przepływy

**A. Pierwsze uruchomienie.** CLI tworzy admina (AUTH-02, hasło z promptu, nie z argumentu) → logowanie →
ekran startowy z checklistą „1. Dodaj użytkownika, 2. Wgraj pierwszy PDF, 3. Zadaj pytanie” → pasek stanu usług.

**B. Upload i obserwacja ingestu (UI-02, UI-08).** Upuść wiele PDF → wybierz miejsce → każdy plik ma własny wiersz i job (D-59) →
kroki z czasem i liczbami (Docling → tabele → chunking → lematyzacja → embeddingi → Qdrant → koszt) →
„Gotowe: 42 chunki” z linkiem do podglądu. Błąd jednego pliku nie blokuje reszty; „Spróbuj ponownie”.

**C. Pytanie i zrozumienie wyniku (UI-03, UI-09, UI-13).** Pytanie → odpowiedź strumieniowana z [1] → klik w cytat
podświetla chunk w dokumencie → zwinięty pasek „Jak to znaleziono” → rozwinięcie: lejek, czasy, koszt, link do trace.

**D. „Czemu nie znalazło” (D-51, D-66).** Z pustego wyniku lub 👎: „Diagnozuj” → wskaż oczekiwany dokument i stronę →
UI wskazuje etap, na którym dowód odpadł (nie było w BM25/kNN · odpadł na Drex P=0,31 < 0,75 · niska pozycja po Cohere · LLM odmówił) →
podpowiedź następnego kroku („sprawdź chunkowanie tej strony”).

**E. Feedback → golden set (UI-05, QA-14).** 👍/👎 w jedno kliknięcie → po 👎 opcjonalny powód → „Dodaj do golden setu”
tworzy **kandydata** w kolejce QA, nie wpis w zbiorze.

**F. Grupy (UI-04, AUTH-05).** Admin → Grupy → nowa → członkowie → podgląd „co zobaczą” → zapis. Usunięcie członka z potwierdzeniem.

**G. Reset hasła (D-18).** Admin → „Ustaw tymczasowe hasło” (pokazane raz, „Kopiuj”) → użytkownik przy pierwszym logowaniu
musi zmienić hasło (propozycja do AUTH-02) → reset unieważnia jego sesje. Na logowaniu: „Poproś administratora o nowe hasło”.

## 4. Podgląd „pod spodem”

### 4.1 Co pokazujemy

| Obszar | Dane | Źródło w kontrakcie | Luka |
|---|---|---|---|
| Ingest | krok, % postępu, czas kroku, liczby (strony, tabele, chunki, tokeny), ostrzeżenia (strona bez tekstu → OCR), koszt embeddingów | `GET /v1/jobs/{id}` i `/events` (`docs/ingest-api.md`) | **zdarzenia SSE ingestu niezdefiniowane** (propozycja niżej, SH-13) |
| Chunki | strona, sekcja, typ, tokeny, lematy, Markdown z Docling | ING-08, UI-08 | — |
| Wyszukiwanie | kandydaci i pozycje po każdym etapie: BM25, kNN, RRF, P(tak) Drex Max, pozycja Cohere | `stages`, SSE `stage`, IDX-07 | `p_yes` i pozycje w `StageEvent` (dziś tylko liczba kandydatów) |
| Czas | `elapsed_ms` per etap, suma vs budżet 2 s (D-111) | `timings_ms` | — |
| Koszt | per etap i razem | — | **brak w OpenAPI** (SH-13, Q-56) |
| Fallbacki | `degraded` (np. `drex_skipped`) z tekstem, co zastąpiło etap | `degraded` | wiadomość po polsku w UI |
| Odpowiedź | cytaty, `abstain`, `clarify`, `refuse` | OpenAPI | — |
| Trace | `trace_id`, link do Langfuse | `X-Trace-Id` | **brak URL Langfuse** — baza z konfiguracji |

### 4.2 Na żywo przez SSE

Istniejące zdarzenia wyszukiwania (`POST /v1/search`, `Accept: text/event-stream`): `stage`, `result`, `error`.
Zdarzenia ingestu poniżej to **propozycja** do SH-13 (`id` monotoniczny, `data` JSON, `: keepalive` co ~15 s):

| Zdarzenie | Pola |
|---|---|
| `job.status` | `job_id`, `doc_id`, `status` ∈ queued, processing, completed, failed, cancelled |
| `job.step` | `step`, `label`, `progress_pct`, `elapsed_ms`, `counts{pages,tables,chunks,tokens}` |
| `job.warning` | `code`, `page?`, `message` |
| `job.done` / `job.error` | `doc_id`, `version`, `chunks` / `code`, `detail` |

Rozszerzenie `stage` (propozycja): `degraded?`, `p_yes?`, pozycje kandydatów, `cost?`.

Transport: `/v1/search` czytany przez `fetch` + `ReadableStream` z własnym małym parserem SSE (`EventSource` nie obsługuje POST);
`GET /jobs/{id}/events` może używać natywnego `EventSource`. Reconnect: backoff 1→2→4→8 s z jitterem, max 5 prób,
potem polling `GET /v1/jobs/{id}` (1–2 s, backoff do 5 s); wyszukiwanie wraca do zwykłego JSON `POST`.
`Last-Event-ID` dla ingestu (serwer odtwarza od `id`+1 albo daje snapshot); wyszukiwanie nie jest wznawialne, pełny retry.
Aktualizacje `job.step` scalamy na `requestAnimationFrame`; maks. ~4 równoległe strumienie (ING-11: serwer 2 joby).
Zamykanie: po zdarzeniu końcowym, przy unmount i przy nowym zapytaniu (`AbortController` — chroni przed wyścigiem starej odpowiedzi).

### 4.3 Poziom szczegółu per rola — progresywne ujawnianie

1. **Poziom 1 (wszyscy):** odpowiedź lub lista z cytatami.
2. **Poziom 2 (domyślnie zwinięty):** jedna linia „Jak to znaleziono · 790 ms · tryb awaryjny”; znacznik `degraded` widoczny zawsze, bo ciche fallbacki wprowadzają w błąd.
3. **Poziom 3 („Tryb diagnostyczny”, zapamiętany per użytkownik):** pełny lejek, odrzuceni, czasy, koszt, link do trace.

Ograniczenia (muszą być egzekwowane przez backend po filtrze ACL, nie przez UI):
nie-admin nigdy nie widzi treści, metadanych, liczników, `doc_id` ani nazw cudzych dokumentów i grup (także jako „odpadł na Drex Max” czy „#12 w BM25”);
nikt poza adminem nie widzi promptu systemowego, ID modeli ani surowego błędu; klucz API dostaje tylko `results`, `sources`, `trace_id`, `abstain`.
Reszta jest w **Q-52**.

**Link do Langfuse.** Trace’y zawierają pełną treść pytań i fragmentów (D-76, Q-38 opcja 2), więc link omija ACL Raggera
dla każdego, kto ma konto Langfuse. Rekomendacja: widoczny tylko dla admina, nie-admin widzi lejek z API Raggera; publiczne linki udostępniania wyłączone;
poza localhost ponownie ocenić Q-38. Pod linkiem opis „(nowa karta)”, `rel="noopener noreferrer"`.

### 4.4 Wizualizacja lejka

- Pionowa lista etapów (jedyny wariant z pełnym tekstem): nazwa, „N → M kandydatów”, czas, koszt, pasek proporcjonalny do ocalałych, tekst „−19 odpadło”.
- Odrzuceni na Drex: `<details>` pod wierszem (tytuł, strona, P(tak)); znacznik progu 0,75 na pasku; poniżej progu pasek kreskowany z ikoną ×. Kolor nigdy jedynym nośnikiem.
- Chipy w karcie wyniku: `BM25 #3 | kNN #1 | RRF #1 | P=0,97 | Cohere #1`; brak pozycji = `—` (jak `stageLabel()` w R0).
- Fallback: etap szary i kreskowany, „pominięto: drex_skipped”, baner ostrzeżenia nad lejkiem.
- Pasek budżetu 2 s z sumą; przekroczenie oznaczone ikoną i tekstem.
- Realizacja etapami: najpierw tekstowa lista etapów, potem paski (największy wzrost złożoności UI).

## 5. Konta, logowanie, sesje, podział użytkowników

Wiążące decyzje: D-01 (login + hasło, argon2, sesja w cookie, bez weryfikacji maila i samodzielnego resetu), D-02 (pole ACL od pierwszego dnia),
D-03/D-18/D-29 (admin zakłada użytkowników i grupy, resetuje hasła, widzi wszystko), D-12 (klucze API per grupa; grupy z CLI, UI w R4), D-17 (localhost).
Poniżej rekomendacje bezpieczeństwa, **niebędące jeszcze decyzjami** — zebrane w Q-54.

- **Cookie:** `HttpOnly`, `Secure` (na localhost po HTTP wyłączone flagą env; na tunelu wymagane), `SameSite=Lax` (rekomendacja: `Strict`), prefiks `__Host-` gdy `Secure`.
  Identyfikator sesji losowy ≥128 bitów, trzymany po stronie serwera (SQLite). Bez JWT w `localStorage`.
- **CSRF:** SameSite + niestandardowy nagłówek lub double-submit token dla POST/PUT/DELETE, kontrola `Origin`, CORS bez `*`.
- **Wygasanie:** idle 8 h, bezwzględnie 7 dni (propozycja), rotacja ID po logowaniu i zmianie hasła; zmiana hasła unieważnia pozostałe sesje.
  Po wygaśnięciu UI przekierowuje na logowanie i zachowuje wpisane pytanie.
- **Wylogowanie:** `POST /logout` kasuje sesję na serwerze; UI czyści stan w pamięci (wyniki, chunki).
- **Brute force:** limit prób per konto i IP (np. 5, potem opóźnienie/lockout 15 min); UI pokazuje 429 „Zbyt wiele prób, spróbuj później”. Admin może odblokować.
- **Brak enumeracji:** jeden komunikat „Nieprawidłowy login lub hasło”, podobny czas odpowiedzi dla nieistniejącego konta (dummy hash).
- **Hasło tymczasowe i pierwszy admin:** pokazywane raz, `must_change_password` blokuje resztę UI; hasła nie trafiają do logów, Sentry ani Langfuse.
  Polityka haseł: min. 12 znaków + lista najczęstszych (propozycja). Pola z `autocomplete` i dozwolonym wklejaniem (WCAG 3.3.8).
- **Grupy i izolacja:** filtr ACL (`owner_id`, `group_ids`) w każdym zapytaniu do Qdrant (AUTH-04); uprawnienia z sesji/klucza, nie z UI;
  `scope` z UI to tylko zawężenie. Usunięcie z grupy działa od następnego żądania.
- **Błędy uprawnień:** jawny `scope` na obcą grupę → 403 (już w ADR i OpenAPI); dokument/chunk/job bez dostępu → rekomendowane 404 („Dokument nie istnieje lub brak dostępu”) — Q-53.
- **Klucze API (UI-04, P1):** pokazywane raz (`SecretOnce`), w bazie hash + prefiks; lista pokazuje nazwę, prefiks, grupy, zakresy, ostatnie użycie;
  zmiana grup klucza wymaga potwierdzenia; rotacja z okresem przejściowym, odwołanie natychmiastowe; limit rate z `Retry-After`; klucz nie zarządza użytkownikami ani kluczami.
- **Kanały wycieku do przetestowania (AUTH-07):** cytaty i `sources`, trace/lejek (pozycje po filtrze), podgląd chunków (UUID, nie sekwencje), SSE `stage` (nic sprzed filtra), cache odpowiedzi (klucz z uprawnieniami), kosz i wersje, Langfuse.

### Bezpieczeństwo frontendu

- Treść z PDF to dane niezaufane: Markdown renderowany bez surowego HTML lub z sanitizacją, zakaz `dangerouslySetInnerHTML` bez niej; linki tylko `http/https` z `rel="noopener noreferrer"`; obrazy zewnętrzne zablokowane. To samo dla cytatów, tytułów, nazw plików i odpowiedzi LLM.
- CSP (rekomendacja): `default-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'` + `nosniff`, `Referrer-Policy: no-referrer`; luz tylko w dev (Vite).
- Brak sekretów w bundlu (żadnego `VITE_*` z kluczem); skan Gitleaks na `dist/`.
- Upload: limit rozmiaru i liczby, typ po magic bytes, nazwa pliku jako dane (nigdy ścieżka).
- RODO (retencja trace’ów i rozmów, eksport, usunięcie konta) — Q-55.

### Scenariusze nadużyć do mapy ryzyk (propozycje oceny; potwierdza właściciel, Q-50)

| # | Scenariusz | Wpływ | Prawdop. | Egzekwuje |
|---|---|---|---|---|
| 1 | Członek lub klucz widzi cudze dokumenty (IDOR, `scope`, cytaty/trace/SSE) | wysoki | średnie | backend |
| 2 | Klucz API pyta o grupy spoza przypisania | wysoki | średnie | backend |
| 3 | Brute force / enumeracja kont na logowaniu | wysoki | średnie (niskie na localhost) | backend; UI pokazuje 429 |
| 4 | Przejęcie sesji / CSRF | wysoki | niskie | backend (flagi, Origin); UI (CSP, brak XSS) |
| 5 | Złośliwy PDF: XSS w Markdown/nazwie pliku, prompt injection, ogromny plik | wysoki / średni | średnie | UI (sanityzacja, CSP); backend (limity) |
| 6 | Nadmiar kosztów przez pętlę klienta lub klucz | średni | średnie | backend; UI blokuje podwójne wysłanie |
| 7 | Wyciek klucza API (logi, bundle, URL) | wysoki | niskie | backend; UI (pokaż raz) |
| 8 | Usunięty z grupy nadal widzi dokumenty (sesja, cache, otwarty SSE) | wysoki | niskie | backend |
| 9 | Dostęp do cudzej treści przez link do Langfuse | średni | średnie | UI (ukrycie linku) + konfiguracja Langfuse |
| 10 | Wyciek jednorazowego hasła po resecie | średni | niskie | backend; UI (pokaż raz) |

Testy abuse (AUTH-07) działają na API bez UI; UI odpowiada za brak XSS, niewyświetlanie zbędnych danych, obsługę 401/403/404/429 i brak sekretów.

## 6. Stany: ładowanie, puste, błędy, brak uprawnień

| Ekran | Pusty | Ładowanie | Błąd | Brak uprawnień |
|---|---|---|---|---|
| Logowanie (UI-01) | — | „Logowanie…” | „Nieprawidłowy login lub hasło.” · 429: „Zbyt wiele prób, spróbuj za minutę.” | — |
| Katalog (UI-07) | „Brak dokumentów. Przeciągnij PDF tutaj, żeby zacząć.” | szkielet wierszy | „Nie udało się wczytać katalogu. Spróbuj ponownie.” | „Dokument nie istnieje lub brak dostępu.” |
| Upload (UI-02) | „Upuść pliki PDF lub wybierz je z dysku.” | postęp per plik | „plik.pdf: nie udało się przetworzyć (Docling). Pozostałe pliki są przetwarzane.” · zły format: „Tylko pliki PDF.” | „Nie możesz dodawać plików do tej grupy.” |
| Podgląd dokumentu (UI-08) | „Dokument nie ma jeszcze chunków. Ingest trwa.” | „Ingest: krok 3 z 6…” | „Ingest zatrzymał się na kroku „Embeddingi”: usługa niedostępna.” [Ponów] | „Dokument nie istnieje lub brak dostępu.” |
| Playground / czat (UI-03, UI-09) | „Zadaj pytanie o wgrane dokumenty.” · bez dokumentów: „Najpierw wgraj dokument.” | „Szukam…”, etapy odhaczają się na żywo | „Nie udało się wyszukać. Spróbuj ponownie. (trace: …)” · 503 `index_unavailable` osobny komunikat | 403 na `scope`: odśwież listę grup |
| Wyniki | „Nie wiem. W Twoich dokumentach nie znalazłem podstaw do odpowiedzi.” + „Zobacz, dlaczego” | — | — | — |
| Tryb awaryjny | — | — | „Odpowiedź w trybie awaryjnym: pominięto ranking Cohere. Wynik może być mniej trafny.” | — |
| Panel admina (UI-04) | „Brak użytkowników poza Tobą.” | szkielet | „Nie udało się zapisać zmian.” | „Ta sekcja jest tylko dla administratora.” (bez wycieku istnienia zasobów) |
| Kosz (D-61) | „Kosz jest pusty. Usunięte dokumenty zostają tu 30 dni.” | — | „Nie udało się przywrócić dokumentu.” | — |
| Sesja | — | — | wygasła: przekierowanie na logowanie z zachowanym pytaniem | 401 → logowanie, 403 → komunikat |

Zasady: „nie wiem” (brak dowodów, D-66) i błąd usługi to dwa różne komunikaty; każdy błąd ma polski tekst i następny krok;
błędy używają `role="alert"`, ładowanie `role="status"`.

## 7. Dostępność i responsywność

**Baza projektu:** VARIANCE 3, MOTION 2, DENSITY 6; Tailwind 4 bez nowego design systemu. Nowe tokeny tylko jako semantyczne aliasy w `@theme`
(`--color-ok`, `--color-warn`, `--color-drop`), bez nowych kolorów. Konwencje z R0 zostają: karta `rounded-xl border-slate-200 bg-white p-5 shadow-sm`,
przycisk `min-h-11 rounded-lg`, pole z `focus:ring-2`.

**WCAG 2.2 AA — wymagania ogólne**
- Kontrast tekstu 4,5:1, elementów UI 3:1 (slate-500 na bieli 4,8:1 dopuszczalny, slate-400 nie).
- `focus-visible` obrys ≥2 px o kontraście 3:1; `focus:ring-2 ring-slate-200` z R0 jest za słaby — wzmocnić. Fokus nie może być zasłonięty przez sticky header (2.4.11, `scroll-padding-top`).
- Cele dotyku ≥24×24 px (2.5.8), cel projektowy 44 px. Każde przeciąganie ma alternatywę (2.5.7). Znaczenie nie zależy od samego koloru (1.4.1).
- Link „Przejdź do treści”, landmarki `header`/`nav`/`main`, hierarchia h1–h3, `<title>` per ekran, `prefers-reduced-motion` = zmiany natychmiastowe.

**Wymagania per komponent**
- Formularze: widoczny `<label>`, `aria-describedby` (hint, błąd), `aria-invalid`, podsumowanie błędów z fokusem po wysłaniu; „pokaż hasło” z `aria-pressed`.
- Dialog: `role=dialog`, `aria-modal`, pułapka fokusu, Esc, powrót fokusu. Ikony z `aria-label`.
- Tabela: `<th scope>`, `aria-sort`; karty mobilne zachowują semantykę listy; jedna główna akcja na wiersz.
- Upload i stepper: `role=progressbar` z `aria-value*`; zmiany statusu w jednym regionie `role=status`.
- Lejek i SSE: kontener `aria-live=polite`, `aria-atomic=false`; komunikat per etap („Drex Max: 11 z 30 przeszło, 388 ms”), nie każdy tick; koniec „Gotowe, 5 wyników”; błąd `role=alert`.
  Wizualizacja paska `aria-hidden`, ta sama informacja w tekście/tabeli; kolejność DOM = kolejność etapów.
- Czat: `role=log`; odpowiedź ogłaszana po zakończeniu zdania (`aria-busy` w trakcie); „Zatrzymaj” dostępne z klawiatury.
- Chunki: lista z nawigacją strzałkami, `aria-current` na wybranym; Markdown semantyczny.
- Sekret jednorazowy: pole `readonly` + „Kopiuj” + komunikat w `status`.

**Responsywność:** <640 px — jedna kolumna, tab-bar, tabele jako karty, podgląd w zakładkach; 640–1023 px — górny pasek, lejek i wyniki w jednej kolumnie;
≥1024 px — sidebar 224 px, dwie kolumny (chunki | Markdown, lejek | wyniki); ≥1280 px — `max-w-7xl` dla playgroundu i jakości.
Reflow na 320 px bez poziomego scrolla (1.4.10), tekst do 200%, bez blokady orientacji.

**Komponenty wielokrotnego użytku:** Button (primary/secondary/danger/icon; loading `aria-busy`), TextField/Select/FileInput, Card, AppShell/Nav,
StatusBadge (ikona + tekst), Banner/Alert, DataTable (karty na mobile), FileDropzone/UploadRow, IngestStepper, ChunkList/MarkdownPane,
FunnelStage, ResultCard, StageChips, CitationChip, ChatMessage/ChatInput, ConfirmDialog, SecretOnce, TraceLink, Tabs, Toast.

**Architektura i wydajność (frontend lead).** Struktura `src/{api,features/{ingest,search,documents},components,routes}`; `App.tsx` tylko shell i router.
Jeden wrapper `fetch` (`api/http.ts`: `signal`, `credentials: same-origin`, typowany `ApiError{code,detail,trace_id,status}`), `api/sse.ts`.
Typy docelowo generowane z OpenAPI (test kontraktu API-01), w R0 ręczne uzupełnione. Stan serwera przez własne hooki (`useJob`, `useSearch`) w R0;
`@tanstack/react-query`, `react-router`, `@tanstack/react-virtual` dopiero przy realnej potrzebie (R4/R5) — Q-51.
Chunki >200: wirtualizacja (w R0 paginacja po stronach). `React.lazy` dla tras dokumentu, czatu, admina, głosu.
Budżety (propozycja, Q-57): początkowy JS ≤150 kB gzip, odpowiedź UI na `stage` <100 ms, brak zadań >50 ms przy 500 chunkach.
`localStorage` tylko na preferencje (np. tryb diagnostyczny), zawsze w `try/catch`.

**Testy UI.** Vitest + RTL: parser SSE (fragmentacja, wielolinijkowe `data:`, `id:`, komentarze), maszyna stanu joba, formularz uploadu
(nie-PDF, wiele plików), `ResultsList` (abstain, degraded, pusto). Współdzielony mock API (dev i testy) walidowany względem OpenAPI.
Scenariusze ryzyka: wyścig dwóch zapytań, zerwany SSE → polling, 401/403/404/429, 503, `abstain` zamiast pustej listy, brak treści dokumentów w konsoli i Sentry (OPS-01),
HTML/skrypt w chunku renderowany jako tekst. Kryteria użyteczności (propozycje, Q-57): od logowania do pierwszej odpowiedzi z cytatem ≤3 min przy pustym systemie z 1 PDF;
pierwszy widoczny etap/token ≤1 s; pierwszy postęp ingestu ≤1 s od upuszczenia; właściciel wskazuje etap, na którym odpadł dowód, w ≤30 s w 5 z 5 przypadków; 👍/👎 w 1 kliknięcie, dodanie do golden setu ≤3.

## 8. Plan wdrożenia

Przyrosty jak w roadmapie (R0–R7); priorytet **P0 tylko, gdy blokuje obecny przyrost** (R0). Żadne nowe zadanie nie blokuje UI-12, więc **nie ma P0**.
Uwaga do UI-12 przed scaleniem (nie P0, bo działa z pollingiem): proxy `/v1`, typy `drex`/`rerank`, obsługa `abstain`/`degraded`, anulowanie zapytań.

### Istniejące zadania (bez zmiany statusu i priorytetu w roadmapie)

| ID | Zadanie | Przyrost | Priorytet UX |
|---|---|---|---|
| UI-12 | Widok R0 (upload, status, chunki, pytanie → pozycje) | R0 | P1 (jest na `feat/r0-ui`) |
| UI-13 | Lejek etapów: P(tak), Cohere, fallbacki | R1 | P1 |
| UI-03 | Playground z odpowiedzią strumieniowaną i lejkiem | R2 | P1 |
| UI-05 | 👍/👎, „dodaj do golden setu”, link do trace | R2 | P1 |
| UI-01 | Logowanie i zmiana hasła | R4 | P1 |
| UI-04 | Panel admina (użytkownicy; grupy i klucze P1) | R4 | P1 |
| UI-02, UI-07, UI-08, UI-10 | Upload wielu PDF, katalog i kosz, podgląd dokumentu, UI chunkowania | R5 | P1 (UI-10 P2) |
| UI-09 | Czat | R6 | P1 |
| UI-11 | Głos | R6 | P2 |
| UI-06 | Werdykt benchmarku | R7 | P2 |

### Nowe zadania (dopisane do `docs/roadmap.md` jako Planned)

| ID | Zadanie | Przyrost | Priorytet | Zależności |
|---|---|---|---|---|
| UI-14 | Podział `App.tsx` na features, `api/http.ts` z `ApiError`, `AbortController` na zapytaniach, współdzielony mock API (dev + testy) zgodny z OpenAPI | R0 | P1 | UI-12 |
| UI-15 | Klient SSE: parser `fetch`+stream, `Last-Event-ID`, backoff, fallback na polling; postęp ingestu i etapy wyszukiwania | R0 | P1 | UI-14, SH-13, Q-56 |
| UI-16 | Shell i nawigacja docelowa (Szukaj, Dokumenty, Jakość, Admin), baner trybu lokalnego, pasek stanu usług | R0 | P1 | UI-12 |
| UI-17 | Podgląd „pod spodem” 3-poziomowy: „Jak to znaleziono”, tryb diagnostyczny, znacznik `degraded`, „nie wiem” vs błąd usługi, „Diagnozuj: czemu nie znalazło” | R1 | P1 | UI-13, UI-15, Q-52, Q-56 |
| UI-18 | Stany sesji i uprawnień: 401/403/404/429, wygaśnięcie sesji z zachowanym pytaniem, ekran „brak dostępu” | R4 | P1 | UI-01, Q-53 |
| UI-19 | Widoczność podglądu per rola (admin/członek/klucz), link do Langfuse tylko wg decyzji | R4 | P1 | UI-17, UI-18, Q-52 |
| UI-20 | Ekran startowy z checklistą pierwszego uruchomienia, wymuszona zmiana hasła, komponent `SecretOnce` (hasło tymczasowe, klucz API) | R4 | P2 | UI-01, UI-04 |
| UI-21 | Wybór zakresu („Scope”: grupy/katalogi) obok pytania (D-72) | R4 | P2 | UI-03, AUTH-05 |
| UI-22 | Bezpieczny render treści z PDF: sanityzacja Markdown, CSP i nagłówki, test XSS | R5 | P1 | UI-08 |
| UI-23 | Wirtualizacja listy chunków i code-splitting tras | R5 | P2 | UI-08, Q-51 |
| UI-24 | CI frontendu: smoke dostępności (axe) i raport rozmiaru bundla | R2 | P2 | SH-06, Q-51 |

### Sprawy do decyzji (`docs/open-questions.md`)

Q-51 nowe zależności frontendu · Q-52 poziom szczegółu podglądu per rola i link do Langfuse · Q-53 widoczność dokumentów dla admina i 404 vs 403 ·
Q-54 parametry logowania i sesji · Q-55 RODO (retencja, eksport, usunięcie konta) · Q-56 koszt, P(tak) i zdarzenia SSE w kontrakcie ·
Q-57 budżety i kryteria użyteczności.
