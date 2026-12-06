# G1 → G2: wnioski z macierzy Ragger TOiPA

Skrót po scaleniu macierzy [#205](https://github.com/fifmazurkiewicz/Ragger/pull/205)
(API 1..5) i [#206](https://github.com/fifmazurkiewicz/Ragger/pull/206) (Answer UI 6..10).
Źródło: [toipa-g1-matrix-ragger.md](toipa-g1-matrix-ragger.md),
[scenariusze](toipa-g1-scenarios.md).

**Wynik G1 (Ragger):** 3 ok, **4** częściowo, **3 błąd** / 10 (stan po nudge 6..10 w macierzy).
Brak jawnych zmyślonych kwot; główne problemy to **fałszywe „nie wiem”** (1..5) i
**clarify zmieszane z odpowiedzią** (6, 7, 10).

## Priorytety na G2

| P | Temat | id | Działanie (kierunek) |
|---|---|---|---|
| **P1** | Retrieval nie wiąże pytania z produktem / właściwym `doc_id` | 1, 5 | „Konto za Zero” / podobne nie podnoszą właściwej tabeli; scope po stronie klienta (SimplyBot `doc_ids`) albo lepsze sygnały w query (rewrite, metadata). |
| **P1** | Kontekst chunka bez nazwy produktu → fałszywy abstain | 2 | Właściwa tabela w top-k, ale model nie przypisuje kwoty (F4); nazwa produktu w `parent_section` / tytule w promptcie albo filtr „tylko gdy produkt w chunku”. |
| **P2** | Odpowiedź zamiast czystego `clarify` | 6 | Nudge: model dopytuje, ale nadal podaje stawki w tej samej turze; prompt clarify-first bez kwot do rozstrzygnięcia produktu. |
| **P2** | `clarify` zmieszane z pełną odpowiedzią | 7, 10 | Dopytanie + lista stawek w jednej turze; rozdzielić „tylko pytanie” vs „odpowiedź po rozstrzygnięciu produktu”. |
| **P2** | Cytat z sąsiedniej tabeli (kwota ok, źródło nie) | 3 | Ryzyko przy różnych stawkach produktów; lepszy rerank / product match albo walidacja zgodności tabeli z pytaniem. |
| **P2** | Abstain vs pusty retrieval | 5 | Oczekiwany `abstain` (oprocentowanie), ale „nie wiem” na 0 fragmentów — ujednolicić komunikat i ewentualnie search poza TOiPA z jasnym odmową. |
| **P3** | Halucynacja oceniona `częściowo` | 6 | Stawki z cytatów, ale zła kierunkowość; śledzić przy poprawkach clarify, nie jako osobny bug kwot. |

## Lista case’ów (fail / clarify / halucynacja)

### `wynik` = błąd (3)

- **1** — `answer` → fałszywe „Nie wiem.”; brak dokumentu Konta za Zero w retrievalu.
- **2** — `answer` → fragment z 0 zł za granicą w kontekście, końcówka „Nie wiem.” (brak nazwy konta w chunku).
- **5** — `abstain` → zerowe fragmenty, abstain przed LLM (treść poza TOiPA, ale ścieżka „pusta”).

### `wynik` = częściowo — kierunek clarify / źródło (4)

- **3** — `answer` — kwota EOG OK, cytat z obcej tabeli niż oczekiwany produkt.
- **6** — `clarify` — po nudge dopytuje o kartę, lecz od razu podaje stawki / kontekst zastrzeżenia.
- **7** — `answer` — „O jakiej karcie…” + od razu 4% / 3,5% z cytatami.
- **10** — `clarify` — dopytuje o konto, ale enumeruje taryfy wielu produktów.

### `halucynacja?` ≠ `nie` (1)

- **6** — `częściowo` (kwoty z fragmentów, błąd kierunku clarify).

## Co zostaje na tabeli (regresja G2)

Po zmianach uruchomić ponownie **id 1, 2, 5, 6** (P1) oraz **3, 7, 10** (P2); **4, 8, 9** jako smoke „bez regresji”.
Bez reindeksu PKOBP w G2, chyba że decyzja właściciela — macierz G1 zakładała ten sam korpus.

## G2 — ścieżka UX Answer (Done)

Scalone [#210](https://github.com/fifmazurkiewicz/Ragger/pull/210)–[#212](https://github.com/fifmazurkiewicz/Ragger/pull/212) (w tym Prettier #211):
kontekstowe „Nie wiem” (0 vs N fragmentów), ostrzeżenie clarify+stawki (6/7/10),
wzorzec końcówki „Nie wiem” przy fragmentach (2), podpis pustego panelu fragmentów (5).
Domknięcie nudge: [#214](https://github.com/fifmazurkiewicz/Ragger/pull/214) — ten sam podpis pustego retrievalu
w Rozmowach Answer (lista fragmentów bieżącej tury).
Nie zastępuje toru backend `feat/g2-toipa-fixes` ([#213](https://github.com/fifmazurkiewicz/Ragger/pull/213)).

## G2 — wynik po poprawkach answer/abstain/prompt

Gałąź `feat/g2-toipa-fixes`, bez ontologii i bez reindeksu. Zmiany:

- **Tytuł dokumentu w kontekście LLM** (`document_title_untrusted`) — tytuły PKO BP to slugi z nazwą
  produktu (np. `02-dzial-i-pko-konto-za-zero`), więc model przypisuje kwotę z chunka bez nazwy konta
  (P1, id 1, 2). Prompt `answer`/`answer_voice` mówi, jak używać tytułu.
- **Dopytanie = samo pytanie** — serwer (`clarification_only`) usuwa z abstain zdania z kwotami i `[n]`,
  zostawia pytanie; bez pytania wolnego od kwot → „Nie wiem.” (P2, id 4, 6, 7, 10). Prompt: albo odpowiedź,
  albo pytanie; ogólne pytania („dlaczego pobrano opłatę?”, „ile kosztuje konto?”) → dopytanie, nie odmowa.
- **„Nie wiem.” z `abstain:false`** to zwykła odmowa, nie `answer_invalid` (id 1 w skrypcie G1).

**Przebieg kontrolny (2026-12-01, 3 powtórzenia po ostatecznej wersji promptu; kierunek stały poza id 5):** fragmenty z żywego
`POST /v1/search` (grupa `simplybot`, ten sam korpus), generacja poprawionym `answer_llm` + promptem
w kontenerze `ragger-local-backend` (bez bramki API-08 i bez przebudowy stacku).

| id | oczekiwany | G1 | G2 | notatka |
|---|---|---|---|---|
| 1 | answer | błąd | ok | 0 zł z cytatem `adebaa01` (`02-dzial-i-pko-konto-za-zero`). |
| 2 | answer | błąd | ok | 0 zł za wypłatę w EOG, cytat z dokumentu Konta za Zero. |
| 3 | answer | częściowo* | błąd | 0 fragmentów z retrievalu → „Nie wiem.” przed LLM; poza zakresem G2 (retrieval/indeks). |
| 4 | clarify | ok | ok | Samo pytanie o konto i rodzaj przelewu, bez kwot. |
| 5 | abstain | błąd* | częściowo | 3/4 przebiegów: dopytanie o rodzaj lokaty (bieżąca vs wycofana), bez liczb; 1/4: 2% z cytatem (stawka jest w TOiPA) — do decyzji, czy `abstain` to właściwe oczekiwanie. |
| 6 | clarify | częściowo | ok | „O jaką kartę chodzi?” bez stawek. |
| 7 | answer | częściowo | częściowo | Czyste dopytanie o kartę (stawka zależy od karty); oczekiwano odpowiedzi. |
| 8 | answer | ok | ok | 4,99 zł z cytatami. |
| 9 | clarify | ok | ok | Dopytanie o rodzaj opłaty (po poprawce promptu; wcześniejsza wersja G2 dawała „Nie wiem.”). |
| 10 | clarify | częściowo | ok | Dopytanie o konto bez taryf. |

\* G1 w macierzy `.md` oceniało wcześniejszą listę pytań 1..5; skrypt G1 dla obecnej listy: id 3 = 0 fragmentów,
id 5 = stawki lokat wycofanych z oferty.

**Wynik G2:** 7 ok, 2 częściowo, 1 błąd / 10 (G1: 3 / 4 / 3). Pozostaje: id 3 (retrieval bez trafień —
reindeks/rewrite poza G2), id 7 (polityka: przy różnych stawkach kart pytać czy podawać wszystkie z cytatami —
decyzja właściciela), id 5 (j.w.). Podgląd `token` przy `stream_tokens` może na chwilę pokazać usunięte kwoty;
UI zastępuje go tekstem z ramki `answer` (G2-REV-01, kontrakt F4-REV-02: `answer` rozstrzyga).

## G3 — UI voice (thin, po macierzy `style: voice`) — Done na `main`

Macierz: [toipa-g3-matrix-ragger-voice.md](toipa-g3-matrix-ragger-voice.md) ([#218](https://github.com/fifmazurkiewicz/Ragger/pull/218)).
Panel odczytu (#215) już usuwa `[n]` przed Web Speech jak klient F3 (`docs/api/voice-channel.md`).
**Nudge UI:** podgląd tekstu do mowy bez znaczników oraz polskie etykiety `answer_timeout` /
`answer_unavailable` przy czasach tury (operator, nie SimplyBot); leftovery #222.
Dopytania bez wariantów (obs. 1 w macierzy G3) — kandydat na prompt `answer_voice`,
poza H0 (kolejka H1+). **G1–G3 Done** — start faz H: sync Archify/docs = H0.
