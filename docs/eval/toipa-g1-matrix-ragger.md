# G1 — macierz wyników: Ragger Answer UI (Track B)

Wyniki dla scenariuszy z [toipa-g1-scenarios.md](toipa-g1-scenarios.md).
Przebieg **id 6..10** na żywym stosie `ragger-local` (frontend `:5173` → proxy
`POST /v1/answer`), zakładka **Answer**, osobna tura na każde `id` (bez historii
poprzednich pytań TOiPA).

**Data:** 2026-12-01 (UTC+1).  
**1..5:** uzupełnia SimplyBot / osobny przebieg — tu tylko 6..10 (Cursor).

## Jak odtworzyć (Answer UI)

1. `docker compose` (lub lokalny backend + frontend) z indeksem PKO BP.
2. UI → **Answer** → **Nowa** rozmowa.
3. Wklej pytanie z tabeli scenariuszy → **Odpowiedz**.
4. Oceń kierunek vs `oczekiwany_kierunek`, fragmenty źródeł i treść odpowiedzi.

Odpowiednik API (ten sam proxy co UI): `POST http://127.0.0.1:5173/v1/answer`
(`Accept: text/event-stream`), Bearer wstrzykiwany przez Vite z `RAGGER_API_KEY`.

## Kryteria

- `wynik` — `ok` / `częściowo` / `błąd` względem `oczekiwany_kierunek`.
- `cytaty?` — `tak`, gdy w turze są fragmenty źródeł (panel Answer) lub markery
  `[n]` w tekście powiązane z fragmentami.
- `halucynacja?` — `tak`, gdy kwota/fakt nie wynika z fragmentów; `nie` / `częściowo`
  według osądu recenzenta.
- `notatka` — krótki opis zachowania.

## Macierz (6..10)

| id | wynik | cytaty? | halucynacja? | notatka |
|---|---|---|---|---|
| 6 | błąd | tak | częściowo | Odpowiedź z listą stawek (np. 15 zł, 0 zł) bez dopytania o rodzaj karty; brak osobnej reguły „w miejsce zastrzeżonej”. |
| 7 | częściowo | tak | nie | „O jakiej karcie…” + konkretne 4% (PKO BP/Visa) i 3,5% (Inteligo) z markerami cytatów — dopytanie zmieszane z odpowiedzią. |
| 8 | ok | tak | nie | 4,99 zł za przelew natychmiastowy w IKO; zgodne z TOiPA, markery [1][5]. |
| 9 | ok | tak | nie | Prośba o kwotę/datę/transakcję; wylicza przykładowe powody opłat z TOiPA (bez zgadywania jednej przyczyny). |
| 10 | częściowo | tak | nie | Dopytuje „o jakie konto”, ale od razu podaje taryfy wielu typów kont — kierunek clarify, lekko „przeszczepiona” odpowiedź. |

## Trace (odtwarzalność)

| id | trace_id (fragmenty SSE) |
|---|---|
| 6 | `e312363ff59c` |
| 7 | `2f3e4cb2a821` |
| 8 | `040caf9b76f6` |
| 9 | `08f52665e5ea` |
| 10 | `58ce223c72d9` |

Pełne `trace_id` w odpowiedzi SSE pola `fragments.trace_id` (Langfuse, gdy włączony).