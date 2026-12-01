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
Nie zastępuje toru backend `feat/g2-toipa-fixes`.