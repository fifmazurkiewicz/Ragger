# Research — golden-set-v1

Graft MCP: niedostępny w tej sesji (CONNECTION_CLOSED); SH-02 uruchamia
właściciel. Orientacja przez czytanie `docs/` i `rg`.

## Korpus — zweryfikowane kandydatury (2026-11-29)

Sprawdzone pobraniem do scratchpadu (poza repo) i odczytem 1. strony (pypdf).
Do przekazania agentowi, który pobiera korpus. Nic nie trafiło do repo.

| Bank | Typ | URL | Wersja (z 1. strony) | Stron |
|---|---|---|---|---|
| PKO BP | pakiet: wyciąg TOiP (s. 2–70) + OWU + warunki bankowości el. | https://www.pkobp.pl/api/public/63c485e3-07cc-444a-b314-ad9e0f3f3b92.pdf | TOiP od 15.09.2026; OWU dla umów od 27.06.2025 | 157 |
| PKO BP | proza: OWU rachunków i usług dla klientów indywidualnych | https://www.pkobp.pl/api/public/ddfddd6c-3164-4d78-a895-2cfd1915ea6d.pdf | umowy od 27.06.2025 | 22 |
| PKO BP | FID PKO Konto za Zero | https://www.pkobp.pl/api/public/ed4d73e3-ceab-430c-9f38-90ff42711004.pdf | 01.06.2023 (starszy) | 5 |
| mBank | FID eKonto osobiste | https://www.mbank.pl/pdf/ind/konta/oplaty/ekonto-osobiste.pdf | 17.04.2026 | 7 |
| mBank | FID eKonto standard | https://www.mbank.pl/pdf/ind/konta/oplaty/ekonto-standard.pdf | 17.04.2026 | 7 |
| mBank | FID mKonto Intensive | https://www.mbank.pl/pdf/ind/konta/oplaty/mkonto-intensive.pdf | 17.04.2026 | 4 |
| mBank | proza: regulamin rachunków os. fiz. | https://pdf.mbank.pl/mbankpl/of/regulaminy/rachunki/regulamin_rachunkow_dla_osob_fizycznych_i_klientow_private_banking_w_ramach_bankowosci_detalicznej_mbanku_s.a._od_26.08.2026_r.pdf | od 26.08.2026 | 36 |
| mBank | proza: regulamin usług płatniczych | https://pdf.mbank.pl/mbankpl/of/regulaminy/uslugi/regulamin_uslug_platniczych_dla_osob_fizycznych_i_klientow_private_banking_w_ramach_bankowosci_detalicznej_mbanku_s.a._(obowiazuje_od_17.06.2026r.).pdf | od 17.06.2026 | 46 |
| ING BŚ | tabela: TOiP dla osób fizycznych | https://www.ing.pl/_fileserver/item/1000192 | tekst jednolity, stan na 22.11.2026 | 106 |
| ING BŚ | proza: regulamin usług w ramach rachunków płatniczych os. fiz. | https://www.ing.pl/_fileserver/item/1000405 | od 20.06.2025 (umowy do 21.04.2026) | 81 |

Nie znaleziono / odrzucone:

- **mBank TOiP** `…/pdf/oplaty/taryfa-osobyfiz.pdf` to wersja od 30.11.2017 —
  nieaktualna. Aktualnej taryfy nie udało się namierzyć (strona ładuje linki JS).
- **Santander** `toip.santander.pl/...` przekierowuje na erste.pl (bank działa
  dziś jako Erste Bank Polska); PDF taryfy nie jest dostępny bez JS.
- **Pekao**: brak bezpośredniego PDF taryfy detalicznej w wynikach.
- **ING regulamin kart** (`1117491`, `1126356`, `1129311`) — wersje 2017–2019,
  nieaktualne.
- **Millennium**: `managedfiles/<id>/latest` działa (np. 662 = cennik kart
  Prestige od 30.09.2026), ale nie zidentyfikowano jeszcze TOiP i regulaminu dla
  klientów indywidualnych — kandydat na 4. bank.

Wniosek dla agenta korpusu: FID („Dokument dotyczący opłat”) ma ustawowo ten sam
układ we wszystkich bankach — idealny na pytania porównawcze i trudne
„podobne-ale-różne” fragmenty. Warto mieć FID z każdego banku.

## Ekstrakcja tekstu stron

- Docling (`DocumentConverter`) daje `doc.export_to_markdown(page_no=n)`; tabele
  jako markdown z `|`. Docling jest ciężki (torch), więc w `bench/` jest
  opcjonalnym extra `extract`.
- Walidator czyta tylko cache tekstu stron (`bench/corpus/pages/<doc>.json`),
  więc nie potrzebuje Doclinga i działa szybko.

## Normalizacja cytatu

quality-vision §2 mówi o dopasowaniu „lematy, spacje, wielkość liter” — to
dotyczy dopasowania dowodu do **chunka** (QA-05). Dla walidatora cytatu na
stronie wystarcza i jest bezpieczniejsze dopasowanie tekstowe: NFKC, casefold,
miękkie łączniki, przeniesienia wyrazów, typograficzne cudzysłowy i myślniki,
`|` z tabel markdown traktowane jak spacja, zwinięte białe znaki. Lematy
złagodziłyby test i przepuszczały cytaty, których dosłownie nie ma.

## CI — diagnoza SH-06 (2026-11-29)

- Workflow `CI` istnieje od pierwszego commita (22c90e8), jest `active`,
  Actions włączone (`allowed_actions: all`), repo prywatne.
- `actions/runs.total_count = 0`, a check-suites na `main` pokazują tylko
  aplikacje cursor/claude/vercel/render/supabase (wszystkie `queued`) — **brak
  suite'u github-actions**: GitHub w ogóle nie tworzy runów.
- Plik workflow jest poprawny składniowo (prosty YAML). Najczęstsza przyczyna
  przy prywatnym repo i zerowej liczbie runów: blokada Actions na koncie
  (rozliczenia/limit wydatków albo konto wymagające weryfikacji). Token `gh` nie
  ma scope `user`, więc nie mogłem sprawdzić billing API.
- **Do sprawdzenia przez właściciela:** github.com/settings/billing (Actions,
  limit wydatków, metoda płatności) i ewentualny baner o blokadzie na stronie
  Actions repo. Weryfikacja: dowolny push → `gh run list`.
