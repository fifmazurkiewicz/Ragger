# G1 — scenariusze TOiPA PKO BP (10 person)

Kanoniczna lista pytań do ręcznej ewaluacji na żywej wiedzy TOiPA (grupa
`simplybot` / lokalny indeks PKO BP). Persony są fikcyjne. Bez reindeksu i bez ontologii.

Pytania, numeracja i oczekiwane kierunki są zgodne z
[listą SimplyBota](https://github.com/fifmazurkiewicz/SimplyBot/blob/f609696/docs/eval/toipa-g1-scenarios.md).

Macierze wyników per system (ta sama numeracja `id`):

- Ragger, skrypt API 1..10: [macierz JSON](toipa-g1-matrix-ragger-script.json)
- Ragger, wcześniejszy przebieg (API 1..5 według poprzedniej listy, Answer UI 6..10): [toipa-g1-matrix-ragger.md](toipa-g1-matrix-ragger.md)
- Ragger, tura głosowa `style: voice` (G3): [toipa-g3-matrix-ragger-voice.md](toipa-g3-matrix-ragger-voice.md)
- SimplyBot czat (Track A): macierz w repo SimplyBot (`toipa-g1-matrix-simplybot.md`)

**Oczekiwany kierunek** — jak powinien zachować się asystent:

- `answer` — TOiPA zawiera odpowiedź; kwota/reguła z cytatem (fragmenty źródeł).
- `clarify` — pytanie wieloznaczne; dopytanie zamiast zgadywania.
- `abstain` — TOiPA nie odpowiada; „nie wiem” bez wymyślonych liczb.

| id | persona | pytanie | oczekiwany_kierunek |
|---|---|---|---|
| 1 | Marta, 34, księgowa, ma Konto za Zero, pilnuje kosztów | Ile płacę miesięcznie za prowadzenie Konta za Zero? | answer |
| 2 | Kuba, 22, student na Erasmusie w Lizbonie | Ile kosztuje wypłata z bankomatu w Portugalii kartą debetową do Konta za Zero? | answer |
| 3 | Ewa, 47, wyjeżdża do Tajlandii | Jaka jest opłata za wypłatę gotówki z bankomatu poza Europejskim Obszarem Gospodarczym? | answer |
| 4 | Pan Henryk, 71, emeryt, rzadko korzysta z bankowości | Ile kosztuje przelew złożony w oddziale? | clarify |
| 5 | Ola, 29, freelancerka, porównuje banki | Jakie jest oprocentowanie lokaty na 12 miesięcy? | abstain |
| 6 | Tomek, 38, zgubił portfel | Ile kosztuje wydanie nowej karty w miejsce zastrzeżonej? | clarify |
| 7 | Natalia, 26, płaci za zakupy w sklepie z USA | Jaka jest prowizja za przewalutowanie płatności kartą w dolarach? | answer |
| 8 | Grzegorz, 55, prowadzi dom, robi przelewy natychmiastowe | Ile kosztuje przelew natychmiastowy Express Elixir w serwisie internetowym? | answer |
| 9 | Kasia, 31, „coś mi zeszło z konta” | Dlaczego bank pobrał mi opłatę? | clarify |
| 10 | Bartek, 19, pierwsze konto | Ile kosztuje konto? | clarify |

Kryteria w macierzy: `wynik`, `cytaty?`, `halucynacja?`, `notatka` — opis w
[macierzy Ragger](toipa-g1-matrix-ragger.md). Priorytety G2:
[toipa-g1-findings-ragger.md](toipa-g1-findings-ragger.md).
