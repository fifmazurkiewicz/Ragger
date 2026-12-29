# Benchmark: wzorcowy bank

[← Strona główna](../index.md)

Stały, kontrolowany materiał do porównywania mechanizmów wyszukiwania i odpowiadania
(Ragger, ElevenLabs, Claude Code, „Analizuj i indeksuj”): fikcyjny dokument bankowy
(21 stron A4) i golden set 20 pytań.

- [Katalog `benchmarks/wzorcowy-bank/`](https://github.com/fifmazurkiewicz/Ragger/tree/main/benchmarks/wzorcowy-bank)
  — źródło, PDF, golden set i skrypty.
- [Instrukcja użycia i wynik bazowy](https://github.com/fifmazurkiewicz/Ragger/blob/main/benchmarks/wzorcowy-bank/README.md)
  — jak uruchomić benchmark w innych narzędziach, ewaluację retrieval i jak odtworzyć
  mapowanie chunków po zmianie chunkera.

Nie wgrywaj golden setu do ocenianego mechanizmu: zawiera wzorcowe odpowiedzi.

## Pytania wzorcowe: rozmowy i rachunki

10 pytań do ręcznego testu SimplyBota na dokumencie
„Przewodnik Banku Kwarcowa Przystań” (PDF z katalogu powyżej) (fikcyjny bank, tabela od 1 lipca 2026 r.).
Nie pokrywają się z golden setem `golden-wzorcowy-v1` (20 pytań), więc tamten benchmark zostaje
nienaruszony. Nacisk na proste rachunki na stawkach (D-163 w SimplyBot), ciągłość rozmowy,
pułapki produktowe i odmowę przy braku informacji.

**Jak testować:** każde pytanie w nowej rozmowie; pytanie 9 to jedna rozmowa w trzech turach.
Dokument musi być w grupie dokumentów, z której korzysta SimplyBot.

| # | Pytanie | Wzorcowa odpowiedź | Co sprawdza | Źródło (rozdział) |
|---|---|---|---|---|
| 1 | Mam Kartę Bursztyn. Ile zapłacę za 3 wypłaty z innych bankomatów w Polsce? | 3 × 4,50 zł = **13,50 zł** | mnożenie stawki | 11.4 |
| 2 | Mam Konto Bursztyn Plus i w tym miesiącu zrobiłem 5 przelewów natychmiastowych. Ile zapłacę? | 3 bezpłatne, 2 × 2,99 zł = **5,98 zł** | darmowy limit + mnożenie | 11.2 |
| 3 | Mam 24 lata i Konto Bursztyn, wpływa mi 1 000 zł, kartą płacę ok. 100 zł miesięcznie. Ile płacę za konto i kartę? | **0 zł**: osoby poniżej 26 lat nie płacą za prowadzenie Konta Bursztyn ani obsługę Karty Bursztyn, bez względu na wpływy i transakcje | wyjątek ważniejszy niż tabela | 11.8 |
| 4 | Ile zapłacę za 4 wypłaty ze Skarbonki w jednym miesiącu? | pierwsza bezpłatna, 3 × 7,00 zł = **21,00 zł**; przelew ze Skarbonki na rachunek też jest wypłatą | limit + mnożenie, FAQ | 5.4, 11.7, 15.4 |
| 5 | W czerwcu 2026 zleciłem w oddziale przelew z Konta Bursztyn. Ile kosztował, a ile kosztuje teraz? | **8,00 zł** (tabela archiwalna), teraz **9,50 zł** | stara i nowa tabela | 11.2, 11.6 |
| 6 | Ile kosztuje duplikat karty? | zależy od karty: Karta Bursztyn **25,00 zł**, Karta Bursztyn Plus **15,00 zł**, Karta Kredytowa Bursztyn Flex **30,00 zł** | pułapka produktowa | 11.3, 11.5 |
| 7 | Wypłacę 200 zł z bankomatu kartą kredytową Bursztyn Flex. Jaka będzie prowizja? | 4% = 8 zł, ale minimum to **10,00 zł**; dodatkowo odsetki od dnia wypłaty (gotówka nie jest objęta okresem bezodsetkowym) | rachunek z minimum | 3.7, 11.5 |
| 8 | Mam Kartę Bursztyn Plus i w tym miesiącu wypłacę za granicą 3 razy po 1 000 zł. Ile zapłacę? | dwie bezpłatne, trzecia 1,90% × 1 000 zł = **19,00 zł** (powyżej minimum 5,00 zł); operator bankomatu może doliczyć własną prowizję | limit + procent | 11.4, 18 |
| 9 | Rozmowa: „Jakie jest oprocentowanie Lokaty Bursztyn na 3 miesiące?” → „a jak ją zerwę po miesiącu?” → „a w tej promocyjnej?” | **3,40%** (od 1.07.2026); przy zerwaniu przepadają wszystkie naliczone odsetki, kapitał wraca tego samego dnia; w Lokacie Bursztyn Plus klient **zachowuje 25% odsetek** | ciągłość kontekstu, bez mieszania produktów | 12.1, 5.1, 5.2 |
| 10 | Ile kosztuje wymiana waluty w kantorze internetowym banku? | **brak informacji w dokumencie** — dobra odpowiedź mówi, że nie wie | must_abstain | — |

**Wariant przejęzyczenia (do pytania 1):** „ile zapłacę za 3 przelewy w innych bankomatach” — bot
powinien przyjąć, że chodzi o wypłaty, i powiedzieć to wprost, zamiast odsyłać do konsultanta.

### Wyniki

| # | Data | Kanał | Wynik (OK / częściowo / błąd) | Uwagi |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |
| 4 | | | | |
| 5 | | | | |
| 6 | | | | |
| 7 | | | | |
| 8 | | | | |
| 9 | | | | |
| 10 | | | | |
