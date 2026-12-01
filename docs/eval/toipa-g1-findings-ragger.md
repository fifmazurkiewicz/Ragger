# G1 → G2: wnioski z macierzy Ragger TOiPA

Skrót po scaleniu macierzy [#205](https://github.com/fifmazurkiewicz/Ragger/pull/205)
(API 1..5) i [#206](https://github.com/fifmazurkiewicz/Ragger/pull/206) (Answer UI 6..10).
Źródło: [toipa-g1-matrix-ragger.md](toipa-g1-matrix-ragger.md),
[scenariusze](toipa-g1-scenarios.md).

**Wynik G1 (Ragger):** 3 ok, 3 częściowo, **4 błąd** / 10. Brak jawnych zmyślonych kwot;
główne problemy to **fałszywe „nie wiem”** i **odpowiedź zamiast dopytania**.

## Priorytety na G2

| P | Temat | id | Działanie (kierunek) |
|---|---|---|---|
| **P1** | Retrieval nie wiąże pytania z produktem / właściwym `doc_id` | 1, 5 | „Konto za Zero” / podobne nie podnoszą właściwej tabeli; scope po stronie klienta (SimplyBot `doc_ids`) albo lepsze sygnały w query (rewrite, metadata). |
| **P1** | Kontekst chunka bez nazwy produktu → fałszywy abstain | 2 | Właściwa tabela w top-k, ale model nie przypisuje kwoty (F4); nazwa produktu w `parent_section` / tytule w promptcie albo filtr „tylko gdy produkt w chunku”. |
| **P1** | Odpowiedź zamiast `clarify` | 6 | Wieloznaczność karty („zastrzeżona”) — model wypisuje stawki bez dopytania; wzmocnić RT/bramkę lub prompt clarify-first (F4). |
| **P2** | `clarify` zmieszane z pełną odpowiedzią | 7, 10 | Dopytanie + lista stawek w jednej turze; rozdzielić „tylko pytanie” vs „odpowiedź po rozstrzygnięciu produktu”. |
| **P2** | Cytat z sąsiedniej tabeli (kwota ok, źródło nie) | 3 | Ryzyko przy różnych stawkach produktów; lepszy rerank / product match albo walidacja zgodności tabeli z pytaniem. |
| **P2** | Abstain vs pusty retrieval | 5 | Oczekiwany `abstain` (oprocentowanie), ale „nie wiem” na 0 fragmentów — ujednolicić komunikat i ewentualnie search poza TOiPA z jasnym odmową. |
| **P3** | Halucynacja oceniona `częściowo` | 6 | Stawki z cytatów, ale zła kierunkowość; śledzić przy poprawkach clarify, nie jako osobny bug kwot. |

## Lista case’ów (fail / clarify / halucynacja)

### `wynik` = błąd (4)

- **1** — `answer` → fałszywe „Nie wiem.”; brak dokumentu Konta za Zero w retrievalu.
- **2** — `answer` → fragment z 0 zł za granicą w kontekście, końcówka „Nie wiem.” (brak nazwy konta w chunku).
- **5** — `abstain` → zerowe fragmenty, abstain przed LLM (treść poza TOiPA, ale ścieżka „pusta”).
- **6** — `clarify` → lista stawek kart bez dopytania o typ karty.

### `wynik` = częściowo — kierunek clarify / źródło (3)

- **3** — `answer` — kwota EOG OK, cytat z obcej tabeli niż oczekiwany produkt.
- **7** — `answer` — „O jakiej karcie…” + od razu 4% / 3,5% z cytatami.
- **10** — `clarify` — dopytuje o konto, ale enumeruje taryfy wielu produktów.

### `halucynacja?` ≠ `nie` (1)

- **6** — `częściowo` (kwoty z fragmentów, błąd kierunku clarify).

## Co zostaje na tabeli (regresja G2)

Po zmianach uruchomić ponownie **id 1, 2, 5, 6** (P1) oraz **3, 7, 10** (P2); **4, 8, 9** jako smoke „bez regresji”.
Bez reindeksu PKOBP w G2, chyba że decyzja właściciela — macierz G1 zakładała ten sam korpus.