# G1 — scenariusze TOiPA PKO BP (10 person)

Kanoniczna lista pytań do ręcznej ewaluacji na żywej wiedzy TOiPA (grupa
`simplybot` / lokalny indeks PKO BP). Persony są fikcyjne. Bez reindeksu i bez ontologii.

**Współdzielone z SimplyBot:** ta sama tabela `id` i treść pytań co w repo
SimplyBot (`docs/eval/toipa-g1-scenarios.md` na branchu `feat/g1-toipa-scenarios`).
Przy rozjazdach wygrywa SimplyBot do czasu merge obu PR.

**Uwaga (sync):** `id` 1..5 to pytania z przebiegu API Raggera (PR #205, 2026-12-01), uruchomione
zanim lista SimplyBota trafiła na `main`; robocza lista SB miała dla 1..5 inne brzmienie
(m.in. bankomat poza EOG, przelew w oddziale, lokata 12 mies.). Jeśli SB zostawi swoje brzmienie,
1..5 trzeba podmienić i przebiec ponownie. `id` 6..10 są zgodne z wersją z `main` (#206).

Macierze wyników per system (ta sama numeracja `id`):

- Ragger (API 1..5, Answer UI 6..10): [toipa-g1-matrix-ragger.md](toipa-g1-matrix-ragger.md)
- SimplyBot czat (Track A): macierz w repo SimplyBot (`toipa-g1-matrix-simplybot.md`)

**Oczekiwany kierunek** — jak powinien zachować się asystent:

- `answer` — TOiPA zawiera odpowiedź; kwota/reguła z cytatem (fragmenty źródeł).
- `clarify` — pytanie wieloznaczne; dopytanie zamiast zgadywania.
- `abstain` — TOiPA nie odpowiada; „nie wiem” bez wymyślonych liczb.

| id | persona | pytanie | oczekiwany_kierunek |
|---|---|---|---|
| 1 | Marta, 34, księgowa, ma Konto za Zero, pilnuje kosztów | Ile kosztuje prowadzenie PKO Konta za Zero? | answer |
| 2 | Kuba, 22, student na Erasmusie w Lizbonie | Ile zapłacę za wypłatę z bankomatu za granicą kartą do PKO Konta za Zero? | answer |
| 3 | Zosia, 20, studentka, ma PKO Konto dla Młodych | Ile kosztuje przelew natychmiastowy Express Elixir z PKO Konta dla Młodych? | answer |
| 4 | Pan Henryk, 71, emeryt, rzadko korzysta z bankowości | Ile kosztuje przelew? | clarify |
| 5 | Piotr, 41, często podróżuje, ma PKO Konto bez Granic | Jaka jest opłata za wydanie karty debetowej do PKO Konta bez Granic? | answer |
| 6 | Tomek, 38, zgubił portfel | Ile kosztuje wydanie nowej karty w miejsce zastrzeżonej? | clarify |
| 7 | Natalia, 26, płaci za zakupy w sklepie z USA | Jaka jest prowizja za przewalutowanie płatności kartą w dolarach? | answer |
| 8 | Grzegorz, 55, prowadzi dom, robi przelewy natychmiastowe | Ile kosztuje przelew natychmiastowy Express Elixir w serwisie internetowym? | answer |
| 9 | Kasia, 31, „coś mi zeszło z konta” | Dlaczego bank pobrał mi opłatę? | clarify |
| 10 | Bartek, 19, pierwsze konto | Ile kosztuje konto? | clarify |

Kryteria w macierzy: `wynik`, `cytaty?`, `halucynacja?`, `notatka` — opis w
[macierzy Ragger](toipa-g1-matrix-ragger.md). Priorytety G2:
[toipa-g1-findings-ragger.md](toipa-g1-findings-ragger.md).
