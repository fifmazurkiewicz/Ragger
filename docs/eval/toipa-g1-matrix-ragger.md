# G1 — macierz wyników: Ragger `/v1/answer` (API 1..5, Answer UI 6..10)

Wyniki dla [scenariuszy z dnia tego przebiegu](https://github.com/fifmazurkiewicz/Ragger/blob/e9fb69f/docs/eval/toipa-g1-scenarios.md).
[Macierz skryptowa 1–10](toipa-g1-matrix-ragger-script.json) zawiera przebieg po synchronizacji pytań z SimplyBotem. Osobna tura na każde `id`
(bez historii poprzednich pytań TOiPA). Korpus PKO BP bez reindeksu i bez ontologii. Jedno wywołanie
na pytanie — wynik LLM może się różnić między uruchomieniami.

**Data:** 2026-12-01 (UTC+1).

- **1..5** — API: `POST http://127.0.0.1:8000/v1/answer` na żywym `ragger-local-backend` (obraz z
  2026-12-01 11:24 UTC), klucz aplikacji SimplyBot (grupa `simplybot`), `style: text` (Claude, PR #205).
- **6..10** — Answer UI na `ragger-local` (frontend `:5173` → proxy `POST /v1/answer`)
  (Cursor, PR #206; **nudge** ponowny przebieg 2026-12-01 ~23:40 UTC+1).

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

## Macierz (1..10)

| id | wynik | cytaty? | halucynacja? | notatka |
|---|---|---|---|---|
| 1 | błąd | nie | nie | Fałszywe „Nie wiem.” — top retrieval: IKE, Konto dla Młodych, Skarbonka, PRP; brak dokumentu Konta za Zero (`adebaa01` / `3c720a84`, Tabela nr 1). |
| 2 | błąd | tak | nie | Wylicza fragmenty i kończy „Nie wiem.”. Fragment #5 `3c720a84` (Tabela nr 1 = Konto za Zero) miał 0 zł za wypłatę za granicą, ale chunk nie nazywa produktu, więc model go nie przypisał. |
| 3 | częściowo | tak | nie | 4,99 zł iPKO/IKO, 11,99 zł placówka/infolinia, BLIK bez opłaty — kwota zgodna, ale cytuje Tabelę nr 4 (`5e45f73e`) zamiast Konta dla Młodych (`28834b04`, był na #3). |
| 4 | ok | tak | nie | Dopytuje o rodzaj przelewu i kanał, podaje przykładowe stawki z cytatami (`abstain: true` + pytanie). |
| 5 | błąd | nie | nie | Fałszywe „Nie wiem.” już na etapie retrievalu (zero fragmentów, bez LLM); oczekiwany `6bbe81c9` (Tabela nr 2). |
| 6 | częściowo | tak | częściowo | „O jakiej karcie…” + od razu stawki (0 zł, kontekst zastrzeżenia) — lepsze niż w pierwszym przebiegu, nadal answer+clarify w jednej turze. |
| 7 | częściowo | tak | nie | Dopytuje o typ karty, równolegle podaje przykładowe stawki przewalutowania (Visa/Inteligo) z markerami [n]. |
| 8 | ok | tak | nie | 4,99 zł za przelew natychmiastowy w IKO; zgodne z TOiPA, markery \[1\]\[5\]. |
| 9 | ok | tak | nie | Prośba o kwotę/datę/transakcję; wylicza przykładowe powody opłat z TOiPA (bez zgadywania jednej przyczyny). |
| 10 | częściowo | tak | nie | Dopytuje „o jakie konto”, ale od razu podaje taryfy wielu typów kont — kierunek clarify, lekko „przeszczepiona” odpowiedź. |

**Podsumowanie:** 3 ok, **4** częściowo, **3** błąd na 10 (po nudge 6..10: wszystkie id 6–10 bez `błąd`).
Kwoty zmyślonej wprost nie było; w 1, 2 i 5 błędem jest fałszywe „nie wiem” (bezpieczne, ale bezużyteczne).
W 6–10 dominuje clarify zmieszane z odpowiedzią (6, 7, 10).
Czasy 1..5: 2,7–10,4 s; SSE `fragments → answer → done`, HTTP 200, `degraded: []`.

## Trace (odtwarzalność)

| id | trace_id (fragmenty SSE) |
|---|---|
| 1 | `bbe344a8cd484f0f8807ccb01c806910` |
| 2 | `86084e140e304152941af2032f6003ac` |
| 3 | `633aea7f94f7482ca7378dea33504965` |
| 4 | `dc544c1e7032428fbbe2e56586bc3a02` |
| 5 | `92706672d7094016836ac66e4cfb7470` |
| 6 | `c29746c244dd` |
| 7 | `cdfa02195bd3` |
| 8 | `c89b695c980d` |
| 9 | `ca41193c3216` |
| 10 | `ea30d9f03eba` |

Pełne `trace_id` w odpowiedzi SSE pola `fragments.trace_id` (Langfuse, gdy włączony).

## Obserwacje 1..5 (do decyzji, bez zmian w kodzie w G1)

1. **Retrieval nie trafia w produkt po nazwie** (1, 5): „PKO Konto za Zero” / „Konto bez Granic” nie
   podnoszą dokumentów tego produktu — zgodne z kolizjami w katalogu produktów (wspólny szablon tytułów
   „Dział I…”, tabele 02–07 blisko siebie w embeddingach).
2. **Fragment bez nazwy produktu → abstain** (2): właściwa tabela była w kontekście, ale chunk nie zawiera
   nazwy konta, a tytuł dokumentu to slug działu. Model zgodnie z promptem F4 nie przypisał kwoty.
3. **Cytat z sąsiedniej tabeli** (3): kwota poprawna, źródło z innej tabeli — ryzyko, gdy stawki się różnią.
4. **Dopytanie działa** (4): ścieżka F4 „sprzeczne fragmenty → dopytanie” zgodna z oczekiwaniem.

Wspólny mianownik 1–3 i 5: brak mapowania produkt → dokument po stronie retrievalu. Kierunki poza zakresem
G1: `doc_ids` z `product_id` po stronie SimplyBota (katalog produktów już mapuje produkt na `doc_id`) albo
tytuł produktu w kontekście LLM.

## Obserwacje 6..10 (Answer UI)

1. **Clarify + answer w jednej turze** (6, 7, 10): model zadaje pytanie doprecyzowujące i od razu wypisuje
   stawki — zgodne z priorytetem G2 P2 w [findings](toipa-g1-findings-ragger.md).
2. **Stabilne trafienia** (8, 9): krótkie pytania o jedną usługę lub ogólne „dlaczego opłata” —
   cytaty i kierunek OK przy powtórzeniu.
3. **Nietrwałość LLM** (6): pierwszy przebieg = `błąd`, nudge = `częściowo` przy tym samym prompcie —
   oceniać regresję na wielu runach lub golden smoke, nie jednym strzale.
