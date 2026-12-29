# Analizuj i reindeksuj (dawniej „Analizuj i indeksuj”) — analiza i rekomendacja

[← Strona główna](../index.md)

Status: **zaktualizowane o decyzję właściciela D-148 (2026-12-25): tryb dialogowy z przeglądem człowieka** (§3). Dokument jest analizą — bez zmian w kodzie,
bez płatnych wywołań LLM, bez reindeksacji. Liczby korpusu pochodzą z odczytu (tylko odczyt) bazy
SQLite i kolekcji Qdrant lokalnej instancji; ceny z publicznego API OpenRouter z dnia 2026-12-25.

## 0. Streszczenie

- **Da się to zrobić i LLM jest tu uzasadniony**, ale tylko tam, gdzie reguły zawodzą: tabele, kontekst produktu,
  metadane. Czyszczenie mechaniczne (OCR, obrazki, duplikaty) powinno zostać bez LLM.
- Koszt jest **niski**: całe obecne PKO (121 PDF, 669 stron) to ok. **0,5–10 USD** za pełny przebieg, zależnie od modelu.
  Ryzykiem nie jest cena, tylko **halucynacje w treści prawnej/finansowej** (opłaty, oprocentowanie).
- Rekomendacja: **wariant B (wzbogacanie chunków) + C (czyszczenie)**, z notatkami z wariantu A tylko jako
  późniejsze P2. Oryginalny tekst zawsze zostaje źródłem cytatu; LLM dodaje warstwę *do wyszukiwania*, nie zastępuje treści.
- **Zasada nadrzędna (decyzja właściciela 2026-12-25):** „Analizuj i reindeksuj” to **specjalny, opcjonalny tryb całej grupy
  uruchamiany ręcznie** (przycisk). **Domyślnie każdy upload jest indeksowany dzisiejszą ścieżką** — bez LLM i bez zmian w obecnym przepływie
  (`POST /v1/documents` → ingest → chunking → indeks). Tryb specjalny to osobna sesja na całej grupie, z powrotem do wersji
  z trybu domyślnego.
- **Tryb dialogowy (D-148):** nie „przycisk i gotowe”, tylko sesja jak czat: LLM analizuje grupę i zadaje pytania → człowiek odpowiada →
  LLM proponuje plan z szacunkiem kosztu → człowiek akceptuje plan (jawna zgoda na reindeksację) → job wykonuje → człowiek **przegląda
  notatki z flagami weryfikacji, edytuje, odrzuca, komentuje** → dopiero „Opublikuj”. Rollback całej grupy do wersji domyślnej. Szczegóły: §3.

## 1. Stan obecny

Przepływ: upload → job → parsowanie → chunkowanie → embedding → Qdrant + BM25 (`docs/ingest-api.md`).

| Etap | Plik | Co robi |
|---|---|---|
| Parsowanie | `backend/src/ragger/ingest/docling.py` | Docling PDF/DOCX → markdown + tabele + strony |
| OCR naprawczy (D-144) | `ingest/worker.py` (`_ocr_repair`) | gdy ≥10 akapitów z krzaczkami i ≥10% — ponowne parsowanie z OCR |
| Chunkowanie (D-143) | `ingest/chunking.py` (`chunk_document`) | usuwa znaczniki obrazów, łączy chunki <20 znaków słownych, odrzuca krzaczki; limit 1500 znaków (`chunk_max_text_chars`), tabele osobnym rodzajem (`kind=table`) |
| Indeks | `ingest/worker.py`, `indexing.py`, `embeddings.py` | embedding `baai/bge-m3`, Qdrant + BM25 |
| Metadane | `doc_metadata.py` | dozwolone klucze tylko `product`, `doc_type` (filtr zawęża wyniki) |
| Reindeksacja | `backend/scripts/reindex_group.py` | zachowuje `doc_id`, tytuł, grupy; domyślnie dry-run |

Wszystko jest deterministyczne i bez LLM. LLM w Raggerze jest dziś tylko w zapytaniach (przepisywanie, decyder, rerank, odpowiedź).

### Liczby korpusu (odczyt 2026-12-25, grupa `pko`)

| Miara | Wartość |
|---|---|
| Aktywne dokumenty | 121 (wszystkie PDF, 45,2 MB), mediana dokumentu 14,7 tys. znaków, największy 374 tys. |
| Strony (z plików PDF) | **669** (maks. 71 na dokument) |
| Chunki w Qdrant | 2 864 (mediana 914 znaków, p90 2 528) |
| Znaki w chunkach | 3,81 mln, z czego tabele 1,93 mln (**51%**, 469 chunków, ok. 3 690 wierszy) |
| Wypełniacze tabel (3+ spacji/myślników) | 1,40 mln znaków (**37%** całości) — tabele markdown są mocno „wypchane” |
| Treść właściwa | ok. 2,4 mln znaków ≈ **0,85–0,9 mln tokenów** (szacunek ±30%) |
| Duplikaty dokładne chunków | 111 (3,9%) |
| Metadane `product` / `doc_type` | **0 z 121** dokumentów (jest tylko `source_url`, `source_page`, `effective_from`) |
| Znaczniki `[telefon]`/`[email]`/`[pesel]`/`[ukryte]` w chunkach | **0 trafień** |

Wnioski z liczb:

1. **Połowa korpusu to tabele**, więc problem „tabele opłat słabo wyszukiwane” dotyczy połowy treści.
2. Filtr po produkcie istnieje, ale **nie jest użyty ani razu** — najtańsza poprawa mieszania produktów (D-138 po stronie SimplyBota).
3. **Znaczniki anonimizacji (D-151 w SB) nie pochodzą z indeksu Raggera** (0 trafień) — to anonimizacja zapytań/historii po stronie
   SimplyBota. „Analizuj i reindeksuj” tego nie naprawi; trzeba to potwierdzić na śladzie i poprawić w SB (zob. §5, pytanie 3).
   Numeracja D-1xx w zleceniu jest częściowo SimplyBota; w Raggerze D-138 to Langfuse, D-143/D-144 to czyszczenie i OCR.

## 2. Warianty

Ceny (za 1 mln tokenów, wejście/wyjście, OpenRouter, 2026-12-25): `google/gemini-3.8-flash` 0,825/4,125 USD (model używany
już w Raggerze), `anthropic/claude-haiku-5.5` 0,10/0,50, `anthropic/claude-sonnet-5.6` 2,00/10,00,
`deepseek/deepseek-v4.1-flash` 0,05/0,24. Źródło: <https://openrouter.ai/api/v1/models> (strony modeli:
`https://openrouter.ai/<id>`). Wiersz „×2” uwzględnia tokeny rozumowania modelu (do podwojenia wyjścia).
Koszt embeddingu przy reindeksacji pominięty — `baai/bge-m3` nie występuje w liście modeli, więc cena nie jest zweryfikowana
(wcześniejsza reindeksacja D-143 to „jeden batch na dokument”).

### Wariant A — „skompilowana baza wiedzy” (notatki per produkt/temat)

**Przepływ:** dokument → LLM tworzy notatki (produkt, temat, fakty, odnośnik `doc_id` + strona) → weryfikator zgodności →
indeksujemy notatki jako osobny `kind=note`; surowe chunki zostają jako fallback.

- **Założenia kosztu:** przebieg 1 — czytanie 0,9 mln tok., notatki ≈40% źródła (0,36 mln); weryfikacja — ponowne czytanie źródła
  i notatek (1,26 mln wej.), +20% powtórek. Razem ≈ 2,6 mln wej. / 0,49 mln wyj.
- **Koszt całego korpusu / na 100 stron:** Gemini 3.8 Flash 4,2 USD (6,2 ×2) / 0,62; Haiku 5.5 0,5 / 0,08; Sonnet 5.6 10,1 (15 ×2) / 1,51;
  DeepSeek V4.1 Flash 0,25 / 0,04.
- **Czas:** 121 dokumentów, ok. 2–5 wywołań na dokument, współbieżność 4 → ok. 20–40 min (duże dokumenty >100 tys. tokenów
  wymagają podziału).
- **Jakość:** największy potencjał dla pytań „porównaj/wszystkie opłaty produktu X” (jedna notatka zamiast 6 chunków), ale też
  największa zmiana: notatki to **nowy tekst**, więc każda odpowiedź może się na nim opierać zamiast na źródle.
- **Ryzyko halucynacji: wysokie** (parafraza liczb, pominięte wyjątki). Wymaga najcięższej weryfikacji (§ weryfikacja niżej).

### Wariant B — wzbogacanie chunków (contextual retrieval)

**Przepływ:**
1. *Kontekst:* dla każdego chunka LLM dostaje tytuł, ścieżkę sekcji i sąsiadów (nie cały dokument) i zwraca 1–2 zdania
   („Tabela opłat za kartę debetową w koncie «Za Zero», obowiązuje od 2026-…”). Zdanie jest doklejane **przed embeddingiem i BM25**,
   ale **nie wchodzi do tekstu cytowanego** (osobne pole `context`, `text` bez zmian).
2. *Tabele:* wiersz → zdanie (np. „Opłata za wypłatę z bankomatu obcego w kraju: 5 zł”) jako dodatkowe pole indeksowane;
   oryginalna tabela zostaje w `text`.
3. *Metadane:* przypisanie `product`/`doc_type` na poziomie dokumentu (zamknięta lista wartości = slugi z katalogu produktów SimplyBota).

- **Założenia kosztu:** 2 864 chunków × ≈2,05 tys. tokenów wej. (chunk + kontekst sekcji + prompt) ≈ 5,9 mln wej., 0,17 mln wyj.;
  tabele: +0,4 mln wej., +0,4 mln wyj. Razem ≈ 6,4 mln wej. / 0,57 mln wyj. Bez cache’u promptu; z cache’em wejście spada
  kilkukrotnie (Gemini i Haiku mają cennik `input_cache_read` ≈ 10% ceny wejścia).
- **Koszt całego korpusu / na 100 stron:** Gemini 3.8 Flash 7,6 USD (10,0 ×2) / 1,14; Haiku 5.5 0,9 (1,2 ×2) / 0,14;
  Sonnet 5.6 18,5 (24,2 ×2) / 2,77; DeepSeek V4.1 Flash 0,46 / 0,07.
- **Czas:** 2 864 małych wywołań, współbieżność 8, ok. 2 s → ok. 12–20 min.
- **Jakość:** poprawa trafności bez zmiany tego, co użytkownik widzi jako źródło; znane z literatury (contextual retrieval) redukcje
  chybionych trafień rzędu dziesiątek procent — **dla Raggera niezmierzone**, dlatego pilotaż (§4).
- **Ryzyko halucynacji: średnie → niskie**, bo halucynacja w kontekście psuje najwyżej *ranking*, a nie cytowaną treść. Wyjątek: zdania
  z tabel zawierają liczby, więc podlegają tej samej kontroli co A (liczby muszą wystąpić w wierszu źródłowym).

### Wariant C — tylko czyszczenie (bez LLM)

**Zakres:** to, co nie wymaga modelu: deduplikacja (111 chunków), usuwanie wypełniaczy tabel (37% znaków — mniej szumu w embeddingu
i BM25), normalizacja biało-znakowa, wykrywanie stron z krzaczkami (D-143/D-144 już istnieje), raport jakości
(`chunk_quality_report.py`). Dodatkowo tani wariant „C+”: LLM tylko do przypisania `product`/`doc_type` na dokument (121 wywołań).

- **Koszt:** C = 0 USD LLM (tylko embedding); C+ ≈ 0,25 USD (Gemini) / 0,03 (Haiku) / 0,01 (DeepSeek) za cały korpus.
- **Czas:** minuty (OCR ponowny na dokument tylko w razie potrzeby — minuty na dokument, D-144).
- **Jakość:** pewna, ale ograniczona — nie rozwiąże ani tabel, ani mieszania produktów (z wyjątkiem C+, który uruchamia istniejący filtr).
- **Ryzyko:** praktycznie zerowe dla treści (nie zmienia słów, tylko usuwa szum).

### Porównanie

| | A: notatki | B: wzbogacanie | C/C+: czyszczenie |
|---|---|---|---|
| Koszt korpusu (Gemini 3.8 Flash) | ≈4–6 USD | ≈8–10 USD | 0 / ≈0,25 USD |
| Koszt korpusu (Haiku 5.5) | ≈0,5–0,8 USD | ≈0,9–1,2 USD | 0 / ≈0,03 USD |
| Czas | 20–40 min | 12–20 min | minuty |
| Tabele | częściowo | **tak** (wiersz→zdanie) | tylko mniej szumu |
| Mieszanie produktów | tak (notatka per produkt) | tak (kontekst + metadane) | tylko C+ |
| Ryzyko halucynacji | wysokie | niskie–średnie | brak |
| Zmiana kontraktu API/UI | duża (nowy `kind`) | mała (pole `context`) | brak |

### Weryfikacja treści generowanej przez LLM (dla A i części B)

Obowiązuje zasada: **nic z LLM nie trafia do indeksu bez automatycznej kontroli, a nic z kontroli niepewnej bez przeglądu człowieka**.

1. **Liczby i daty:** każda liczba, kwota, procent i data w wyniku musi wystąpić literalnie (po normalizacji `1 234,50` / `1234.50`) w tekście
   źródłowym tego samego chunka/strony. Brak → odrzucenie. To deterministyczny test, bez LLM.
2. **Cytaty dosłowne:** notatka zawiera fragmenty źródła w cudzysłowie; test: fragment jest podciągiem źródła.
3. **Odnośnik:** każde twierdzenie ma `doc_id` + strona; strona musi istnieć i zawierać cytat.
4. **Sprawdzacz zgodności (LLM-sędzia, inny model niż generator):** pyta „czy notatka wynika wyłącznie ze źródła?”; wynik
   `supported / partial / unsupported`; tylko `supported` jest publikowane automatycznie.
5. **Próba kontrolna:** losowe 5% wyników do przeglądu człowieka w podglądzie przed publikacją; wskaźnik odrzuceń >10% zatrzymuje job.
6. **Brak nowej treści w cytacie:** odpowiedź zawsze cytuje oryginalny `text`; warstwa LLM jest tylko w polach indeksowanych (B) albo oznaczona
   w UI jako „notatka” (A).

## 3. Architektura rekomendowanego trybu: dialog z człowiekiem, przegląd, publikacja

> **Decyzja właściciela (2026-12-25, D-148) — nadrzędna wobec wcześniejszej wersji tego dokumentu.** Tryb **nie działa na sztywnych
> regułach ani jako jeden „przycisk i gotowe”**. To **sesja dialogowa** (jak czat) na całej grupie: LLM analizuje dokumenty i zadaje
> pytania, człowiek odpowiada, LLM proponuje plan, człowiek go akceptuje, job wykonuje plan, a człowiek **przegląda wynik przed
> publikacją**. Poprzedni model „estimate → job → raport → publish” jest zastąpiony sesją (§3.3); jego endpointy `.../analyze-reindex/estimate`,
> `.../analyze-reindex` i `.../jobs/*` **nie powstają**.

### 3.0 Rola: „Asystent porządkowania danych”

Tryb jest **pomocnikiem człowieka, nie automatem z regułami**. Asystent *prowadzi* użytkownika: tłumaczy, co znalazł w dokumentach grupy,
proponuje rozwiązania, dopytuje i doradza — **a decyzje zostawia człowiekowi**. Wynika z tego ton i kontrakt:

- **Ton:** spokojny, konkretny, po polsku, per „Ty/Państwo” zgodnie z produktem; mówi, *co zauważył i dlaczego to ważne*, zanim zapyta; nie
  używa żargonu technicznego (zamiast „dedupe” — „te dwa dokumenty zawierają ten sam tekst”). Nigdy nie udaje pewności: gdy zgaduje, mówi to
  („wygląda na…, potwierdzisz?”). Nie podejmuje decyzji o treści finansowej sam — pyta.
- **Pytanie ma zawsze:** krótkie uzasadnienie (dlaczego pytam), **rekomendację** asystenta (`suggested`), gotowe opcje odpowiedzi i możliwość
  odpowiedzi własnymi słowami.
- **Propozycje na jedno kliknięcie:** wiadomość asystenta może zawierać `proposals` — gotowe odpowiedzi/akcje („Tak, dziel tabele per produkt”,
  „Obowiązuje wersja z 2026”, „Zaproponuj plan”), które UI wysyła jako wiadomość człowieka jednym kliknięciem. Człowiek zawsze może odpowiedzieć
  własnym tekstem zamiast propozycji.
- **Przykładowy dialog:**

  > **Asystent:** Przejrzałem 12 dokumentów (81 stron). Trzy z nich — „Konto Zero — tabela opłat 2025”, „…2026” i „…2026 (korekta)” — opisują to
  > samo konto w różnych wersjach, a liczby w tabelach się różnią (np. opłata za kartę). Gdybym zindeksował wszystkie trzy, wyszukiwarka mogłaby
  > podać nieaktualną kwotę. **Która wersja obowiązuje?**
  > *«Obowiązuje 2026 (korekta)» «Obowiązuje 2026» «Zostaw wszystkie, oznacz wersje» «Opiszę sam»* — moja rekomendacja: pierwsza opcja.
  >
  > **Człowiek:** Obowiązuje korekta, starsze pomiń.
  >
  > **Asystent:** Dobrze, dwa starsze wyłączę z nowego indeksu (zostaną w wersji domyślnej). Jeszcze jedno: tabele opłat stanowią ok. połowy treści
  > — czy dzielić je na osobne wpisy per produkt? Ułatwia to wyszukiwanie, ale zwiększy liczbę notatek do przejrzenia (ok. 40).
  > *«Tak, per produkt» «Nie» «Zaproponuj plan»*

### 3.1 Zasady (bez zmian względem decyzji właściciela)

1. **Tryb specjalny, ręcznie, na CAŁEJ GRUPIE.** Zwykły upload (`POST /v1/documents` → ingest → chunking → indeks) pozostaje **bez zmian i bez LLM**;
   upload nigdy sam nie uruchamia sesji. Nie ma ustawienia „automatycznie po uploadzie”. Nie ma wariantu per dokument (dokument pusty/uszkodzony
   jest pomijany i raportowany).
2. **Wersja domyślna jest nietykalna.** Wynik zwykłego ingestu (`default`) jest zawsze zachowany; sesja czyta chunki i pliki źródłowe,
   nie modyfikuje ich. Wynik sesji to osobna wersja indeksu grupy, aktywna dopiero po **Opublikuj**.
3. **Brak publikacji bez zgody człowieka** — dwie bramki egzekwowane po stronie serwera: (a) **akceptacja planu** = jawna zgoda na koszt
   i reindeksację grupy; (b) **publikacja** po przeglądzie (§3.4). Tryb jest **włączony na stałe** (decyzja właściciela, bez flagi środowiskowej); dostęp kontroluje scope klucza `analyze_reindex` i rola właściciela/admina grupy. Zwykły upload działa bez zmian. **Publikacja nie czeka na weryfikację wszystkich pozycji:** pozycje `pending` przechodzą, blokują tylko oflagowane i nierozstrzygnięte (decyzja właściciela).
4. **Rollback całej grupy** do wersji `default` w każdej chwili, jednym ruchem, bez kosztu LLM i bez ponownego ingestu.
5. **Weryfikacja jak w §2** (liczby muszą wystąpić w źródle, cytaty dosłowne, strona istnieje, inny model sprawdza), a **jej wyniki są widoczne
   w przeglądzie** przy każdej notatce.

### 3.2 Stany sesji

```mermaid
stateDiagram-v2
    [*] --> analyzing: POST sessions (zgoda na limit kosztu)
    analyzing --> awaiting_answers: raport + pytania
    awaiting_answers --> analyzing: wiadomość człowieka (LLM może dopytać)
    awaiting_answers --> planning: wiadomość z request_plan=true
    planning --> awaiting_plan_approval: plan + szacunek kosztu
    awaiting_plan_approval --> planning: wiadomość z uwagą do planu (rewizja)
    awaiting_plan_approval --> running: POST plan/approve (jawna zgoda)
    running --> review: job zakończony, wyniki zweryfikowane
    review --> review: edycja / akceptacja / odrzucenie / komentarz „popraw”
    review --> published: POST publish (po przeglądzie)
    published --> rolled_back: POST rollback
    analyzing --> failed
    planning --> failed
    running --> failed: błąd albo twardy limit kosztu
    review --> cancelled: DELETE (niepublikowane)
    awaiting_answers --> cancelled: DELETE
    awaiting_plan_approval --> cancelled: DELETE
    failed --> [*]
    rolled_back --> [*]
    cancelled --> [*]
```

| Stan | Znaczenie | Kto działa |
|---|---|---|
| `analyzing` | LLM czyta dokumenty grupy (struktura, produkty, tabele, szum, duplikaty, wersje dokumentów) albo odpowiada na wiadomość | system |
| `awaiting_answers` | raport i **pytania** do człowieka (np. „Te 3 dokumenty opisują Konto X w różnych wersjach — która obowiązuje?”, „Czy tabele opłat dzielić per produkt?”, „Jak nazwać produkty?”) | człowiek |
| `planning` | LLM składa **plan** porządkowania z odpowiedzi człowieka | system |
| `awaiting_plan_approval` | plan (lista operacji) i **szacunek kosztu**; człowiek może zgłosić uwagi (wraca do `planning`) albo zatwierdzić | człowiek |
| `running` | job asynchroniczny wykonuje zatwierdzony plan i weryfikuje wyniki; zapis do **nieaktywnej** wersji | system |
| `review` | lista notatek/fragmentów do przeglądu; nic nie jest jeszcze widoczne w wyszukiwaniu | człowiek |
| `published` | aktywna wersja grupy = wynik sesji | — |
| `rolled_back` | grupa wróciła do `default`; sesja zamknięta (kolejna próba = nowa sesja) | — |
| `failed` | błąd techniczny albo **twardy limit kosztu**; wersja aktywna bez zmian, częściowe wyniki nie są publikowalne | — |
| `cancelled` | anulowana przed publikacją (dodane względem listy właściciela; potrzebne dla `DELETE`) | — |

Jedna aktywna sesja na grupę (druga → 409 `session_active`; aktywna = każdy stan poza `published`, `rolled_back`, `failed`, `cancelled`).
Stan `published` blokuje start nowej sesji do czasu rollbacku albo — świadomie — nowej sesji, która po publikacji zastąpi bieżącą wersję
analizowaną (poprzednia wersja pozostaje do rollbacku do `default`).

### 3.3 Przebieg i kontrakt API

Kontrakt: [`docs/api/analyze-reindex.openapi.yaml`](../api/analyze-reindex.openapi.yaml) (wersja robocza, bez kodu; po implementacji
wchodzi do `search.openapi.yaml` jako addytywne 3.3.0 wg `docs/api/versioning.md`).

| Krok | Endpoint | Uwagi |
|---|---|---|
| Start | `POST /v1/groups/{id}/analyze-reindex/sessions` | body: `max_cost_usd` (twardy limit **całej sesji**, nie wyższy niż limit serwera), opcjonalnie `model`, `verifier_model`; to zgoda na koszt *analizy i dialogu*; snapshot dokumentów grupy |
| Lista / stan | `GET .../sessions`, `GET .../sessions/{sid}` | stan, koszt poniesiony i limit, raport analizy, bieżący plan, postęp joba |
| Dialog | `POST .../sessions/{sid}/messages` (+ `GET` historia) | wiadomość człowieka z odpowiedziami na pytania (`answers[]`); `request_plan=true` = „masz dość, proponuj plan”; odpowiedź asynchroniczna (202), wynik jako nowa wiadomość `assistant` |
| Plan | `GET .../sessions/{sid}/plan` | operacje + szacunek kosztu (zakres) i czasu |
| Zgoda | `POST .../sessions/{sid}/plan/approve` | wymaga `plan_id` bieżącego planu i `confirm_cost_usd` ≥ górny szacunek (inaczej 422); suma szacunku musi mieścić się w pozostałym limicie sesji |
| Przegląd | `GET .../sessions/{sid}/items` | filtry: `status`, `flagged`, `product`, `doc_id`; paginacja kursorem |
| Edycja | `PATCH .../sessions/{sid}/items/{iid}` | `status` (`accepted`/`rejected`/`pending`), `text` (edycja ręczna, weryfikowana deterministycznie od nowa), `comment` („popraw” → LLM regeneruje notatkę, koszt wlicza się w limit) |
| Publikacja | `POST .../sessions/{sid}/publish` | tylko ze stanu `review`; blokada, gdy są pozycje `regenerating` albo oflagowane i nierozstrzygnięte (nie `accepted`/`rejected`); body `confirm: true` |
| Powrót | `POST .../sessions/{sid}/rollback` | z `published` do `default`, bez kosztu |
| Anulowanie | `DELETE .../sessions/{sid}` | tylko niepublikowane; opublikowane → rollback |
| Postęp | `GET .../sessions/{sid}/events` (SSE) | zmiany stanu, postęp joba, koszt |

Pozycja przeglądu (`item`) to jednostka nowej wersji indeksu — notatka albo uporządkowany fragment — z: treścią, `product` i `doc_type`,
źródłem (`doc_id`, strona, odnośnik `source_url` do strony źródła, cytowane fragmenty dosłowne), **flagami weryfikacji** (np.
`number_not_in_source` z wartością, `quote_not_verbatim`, `page_missing`, werdykt sędziego `supported/partial/unsupported`),
statusem przeglądu i historią komentarzy. **Odrzucona pozycja nie znika z indeksu bez śladu:** w wersji opublikowanej jej miejsce zajmują
oryginalne fragmenty źródłowe z wersji `default` (nic nie ginie z wyników). Pozycje oflagowane **nigdy** nie są publikowane „po cichu” —
wymagają jawnej akceptacji albo odrzucenia. **Fragment bez pozycji** (nieudana partia, restart, pominięcie przez generator) zostaje
widoczny bez zmian: publikacja zastępuje tylko fragmenty będące źródłem publikowanych pozycji i ich dokładne duplikaty (D-154).

### 3.4 Publikacja, wersje i nowe dokumenty

- **Wersje:** `default` zawsze istnieje; wynik sesji to nowa kolekcja Qdrant zapisywana w stanie `running`, przełączana **aliasem**
  dopiero przy `publish` (mechanizm aliasu istnieje: `qdrant_collection_alias`, `docs/qdrant-restore.md`). Publikacja i rollback to
  zmiana aliasu — atomowa, bez kosztu LLM i bez kasowania danych. Przed publikacją snapshot Qdrant.
- **Wyszukiwanie** wybiera wersję server-side wg stanu grupy; klient (SimplyBot) nie zmienia zapytań.
- **Dokumenty dodane do grupy po starcie sesji:** nowy dokument jest indeksowany starym trybem i pozostaje w `default`; wyszukiwanie w grupie
  opublikowanej obejmuje wersję analizowaną **oraz** takie dokumenty (nic nie znika z wyników). Nowa wersja pliku już przeanalizowanego dokumentu
  (`PUT /v1/documents/{doc_id}`, D-56) wraca do `default` (unieważnienie przez `content_hash`) — nigdy nie serwujemy analizy nieaktualnej treści.
  Grupa pokazuje „N dokumentów poza analizą”; kolejna sesja obejmuje całą grupę ponownie (opcja 1 z wcześniejszej analizy: tylko ręcznie).

### 3.5 Uprawnienia, koszt, obserwowalność

- **Kto:** właściciel/administrator grupy (rola z `memberships`) albo admin Raggera; klucz API ze scope `analyze_reindex` (nowy, domyślnie wyłączony,
  dla SimplyBota). Członek z `read`/`write` nie może; cudza grupa → 404 jak w ACL (`docs/acl.md`). Treść dokumentów idzie do zewnętrznego
  dostawcy LLM — przed użyciem na prawdziwych danych wymagana zgoda właściciela (D-138: dziś środowisko nieprodukcyjne).
- **Koszt:** twardy `max_cost_usd` **na sesję** (ustawialny przy starcie, z sufitem serwera) obejmuje analizę, dialog, plan, job, regeneracje i
  weryfikację. Przekroczenie zatrzymuje job (`failed`, kod `cost_limit_reached`), nie kontynuuje „po cichu”; kolejne wywołania LLM w sesji są
  odrzucane. Zatwierdzenie planu sprawdza, że górny szacunek mieści się w pozostałym limicie. Koszt zapisuje `spend.py` na koncie klucza
  (nowa ścieżka „analiza grupy”). 1 retry na wywołanie LLM; brak automatycznych ponowień całego joba. Cache wyniku po
  `content_hash` + wersja promptu/modelu.
- **Modele (OpenRouter, wybór w ustawieniach; D-152):** generator — `google/gemini-3.8-flash` (0,825/4,125 USD za 1 mln tokenów, już
  używany w Raggerze); weryfikator — `anthropic/claude-haiku-5.5` (0,10/0,50; **inna rodzina** niż generator); serwer **odrzuca** ten sam
  model w obu rolach. Wcześniej role były odwrotne; zmiana po powtarzających się `llm_unavailable` na Haiku w 3 sesjach 26–28.12.2026.
- **Langfuse** (`docs/ops/langfuse-guide.md`): jeden ślad na sesję, span na każdy krok (analiza, tura dialogu, plan, dokument w jobie, weryfikacja,
  regeneracja) z modelem, tokenami, kosztem i wynikiem weryfikacji. Treść dokumentów w śladach podlega D-138.

### 3.6 Co widzi użytkownik w SimplyBocie

1. Przycisk **„Analizuj i reindeksuj”** przy grupie (tylko uprawnieni) → okno z limitem kosztu sesji; po starcie panel czatu z **Asystentem porządkowania danych**.
2. Widok czatu: wiadomości asystenta (wyjaśnienie, co znalazł i dlaczego pyta), pytania z uzasadnieniem i rekomendacją, **przyciski propozycji na jedno kliknięcie** (`proposals`, `options`) obok pola na własną odpowiedź; człowiek odpowiada wieloturowo; stale dostępny przycisk „Zaproponuj plan”. Ton i etykiety bez żargonu.
3. Widok planu: lista operacji, szacunek kosztu i czasu, **Zatwierdź plan** (jawna zgoda na reindeksację grupy) albo uwagi.
4. Pasek postępu (SSE) w czasie joba.
5. **Przegląd:** lista notatek z produktem/typem, odnośnikiem do strony źródła, flagami weryfikacji; edycja treści, akceptacja/odrzucenie,
   komentarz „popraw”; filtr „tylko oflagowane”.
6. **Opublikuj**; po publikacji **Cofnij do wersji domyślnej**.

### 3.6a Analiza pojedynczego dokumentu — zmiany na żywo (rozszerzenie D-148)

Oprócz trybu grupowego ten sam asystent można uruchomić **ręcznie na jednym dokumencie** (`/v1/documents/{doc_id}/analyze-reindex/sessions`).
Zwykły upload nadal idzie starym trybem. Sesja dokumentu **dzieli z grupową** model danych (sesje, wiadomości, plan, pozycje przeglądu), weryfikator,
limit kosztu, uprawnienia i wersjonowanie; różni ją zakres (`scope=document`, `doc_id`) i to, że **użytkownik widzi zmiany w trakcie pracy asystenta**.

- **UI dwukolumnowe:** po lewej czat z asystentem, po prawej treść dokumentu **w postaci, która pójdzie do indeksu** (tekst/notatki/fragmenty).
  Zmiany pojawiają się na żywo i są podświetlone jak sugestie w edytorze: dodane, usunięte (pominięte fragmenty źródłowe, np. duplikaty), zmienione
  (różnica względem `source.original_text`). Każdą zmianę można **zaakceptować/odrzucić**, tekst **edytować ręcznie**, a ostatnią zmianę **cofnąć**.
- **Po zakończeniu:** podgląd, **Opublikuj** (reindeksacja *tylko tego dokumentu*; reszta grupy bez zmian), **Wycofaj** do wersji ze starego trybu.
- **Strumień zmian: SSE, nie WebSocket.** Ruch jest jednokierunkowy (serwer → klient), a akcje człowieka to zwykłe `POST`/`PATCH`; SSE to zwykły HTTP,
  więc przechodzi przez proxy SimplyBota (bot-core) bez obsługi upgrade, ma wbudowane wznawianie (`Last-Event-ID`) i jest spójne z innymi strumieniami
  Raggera. WebSocket dałby kanał dwukierunkowy, którego nie potrzebujemy, kosztem proxy, sesji sticky i własnego protokołu wznowień.
- **Protokół zmian:** zdarzenie `change` z rosnącym `seq` (typy `item_added`, `item_updated`, `item_status`, `item_removed`, `source_dropped`), stabilne
  `item_id` pozycji, `revision` rosnące przy każdej zmianie. Wznowienie: `Last-Event-ID`/`after_seq`; nowy klient: snapshot `GET .../items` (`last_seq`) i strumień od niego.
  **Konflikt** ręcznej edycji z równoległą zmianą asystenta: `PATCH` z `base_revision`, niezgodny → 409 `revision_conflict`. **Cofnięcie:** `POST .../items/{id}/undo`
  (nowe zdarzenie, historii się nie przepisuje).
- **Konflikty zakresów:** sesja grupowa wyklucza aktywne sesje dokumentów tej grupy i odwrotnie; publikacja sesji dokumentu przy opublikowanej sesji
  grupowej obejmującej ten dokument → 409 `group_session_published`; publikacja sesji grupowej automatycznie zastępuje opublikowane sesje dokumentów grupy.

**Przykładowy dialog dla dokumentu** (prawa kolumna aktualizuje się na bieżąco):

> **Asystent:** Zacząłem od „Tabela opłat i prowizji — Konto Zero”. To 14 stron, z czego 9 to tabele. Widzę, że w tabelach jest dużo pustych kresek i spacji,
> a strona 6 powtarza tekst ze strony 5 — usunąłem duplikat (zobaczysz go przekreślonego po prawej). **Czy opłaty dzielić na osobne wpisy per rodzaj karty?**
> *«Tak, per rodzaj karty» «Zostaw jedną tabelą» «Opiszę sam»* — polecam pierwszą: wyszukiwarka trafi wtedy w konkretną kartę.
>
> **Człowiek:** *(klika „Tak, per rodzaj karty”)*
>
> **Asystent:** Dobrze. Dodaję wpisy — po prawej pojawia się „Karta debetowa: opłata roczna…” (zielone). Jedna liczba w wierszu o bankomacie nie zgadza się ze źródłem,
> więc ją oznaczyłem żółtą flagą — sprawdź proszę. *(użytkownik poprawia liczbę ręcznie, potem klika „Cofnij” przy jednym z wpisów, który mu się nie podoba)*
>
> **Asystent:** Gotowe: 11 wpisów, 1 do decyzji. Gdy zaakceptujesz, kliknij **Opublikuj** — zreindeksuję tylko ten dokument; w każdej chwili możesz wrócić do wersji ze starego trybu.

### 3.7 Diagram przepływu

Edytowalne źródło + zwalidowany HTML (skill Archify) powstaną razem z implementacją backendu; tu źródło mermaid.

```mermaid
sequenceDiagram
    actor U as Właściciel grupy
    participant SB as SimplyBot (UI)
    participant R as Ragger API
    participant J as Job sesji (worker)
    participant L as LLM generator (OpenRouter)
    participant V as LLM weryfikator (inny model)
    participant Q as Qdrant (nowa kolekcja)

    U->>SB: „Analizuj i reindeksuj” + limit kosztu
    SB->>R: POST .../sessions (max_cost_usd)
    R-->>SB: 202 session (analyzing)
    R->>L: analiza dokumentów grupy
    L-->>R: raport + pytania
    R-->>SB: stan awaiting_answers
    loop dialog
        U->>SB: odpowiedzi
        SB->>R: POST .../messages
        R->>L: tura dialogu
        L-->>R: dopytanie albo gotowość
    end
    U->>SB: „Zaproponuj plan”
    SB->>R: POST .../messages (request_plan)
    R->>L: plan + szacunek kosztu
    R-->>SB: awaiting_plan_approval
    U->>SB: Zatwierdź plan (confirm_cost_usd)
    SB->>R: POST .../plan/approve
    R->>J: job
    loop dokument
        J->>L: notatki, kontekst, wiersz→zdanie
        J->>J: liczby, cytaty, strona (deterministycznie)
        J->>V: sprawdzenie zgodności ze źródłem
        J->>Q: zapis do nieaktywnej kolekcji
    end
    J-->>R: stan review
    U->>SB: przegląd, edycje, „popraw”, akceptacje
    SB->>R: GET items / PATCH item
    U->>SB: Opublikuj
    SB->>R: POST .../publish
    R->>Q: przełączenie aliasu
    Note over R,Q: rollback = powrót aliasu do default
```

## 4. Plan pilotażu

1. **Zakres:** dokument wzorcowy z `benchmarks/wzorcowy-bank/` (przygotowuje równolegle sesja benchmarku; nazwa katalogu uzgodniona,
   treść nie jest wymagana do zaplanowania) + jeden–dwa reprezentatywne dokumenty PKO z tabelami opłat, w tym jeden z naprawianym OCR (D-144).
   Nie cała grupa `pko` — 121 dokumentów dopiero po wyniku pilotażu.
2. **Odizolowanie:** osobna kolekcja Qdrant i osobna grupa testowa; bez zmiany produkcyjnego aliasu; bez restartu wspólnych aplikacji.
3. **Metryki przed/po na golden secie** (`docs/architecture/golden-set.html`, `bench/`): recall@k i MRR trafień, odsetek pytań
   z poprawnym dokumentem w top-k, trafność odpowiedzi (sędzia), odsetek abstain, p50/p95 czasu, liczba chunków i rozmiar indeksu,
   koszt joba. Osobna podgrupa pytań: tabele opłat/oprocentowania, pytania wieloproduktowe (mieszanie produktów).
4. **Metryki bezpieczeństwa treści:** odsetek zdań odrzuconych przez weryfikację liczb, wynik próby ręcznej 5%, liczba przypadków
   „liczba w kontekście, której nie ma w źródle” (cel: 0 opublikowanych).
5. **Kryterium sukcesu (propozycja):** poprawa recall@5 na pytaniach tabelarycznych ≥ 10 pp i brak spadku na pozostałych >2 pp;
   0 opublikowanych liczb spoza źródła; koszt na 100 stron ≤ 2 USD. Progi do potwierdzenia przez właściciela.
6. **Porównanie wariantów:** C vs C+ vs B na tym samym secie (A tylko jeśli B+C nie wystarczy), 2 modele (Haiku 5.5 vs Gemini 3.8 Flash),
   pomiar jakości na koszt — pełny pilotaż to rząd 1–3 USD.
7. **Wynik:** raport w `docs/eval/` i decyzja go/no-go (wpis D-1xx w `docs/vision.md`).

## 5. Rekomendacja i otwarte pytania

### Priorytety

| Priorytet | Co | Dlaczego |
|---|---|---|
| **P0** | C+: przypisanie `product`/`doc_type` do 121 dokumentów (LLM ≈0,03–0,25 USD lub reguły z nazw plików/katalogu produktów) i użycie filtra po stronie SimplyBota | najtańsze (centy), uruchamia już istniejący filtr, adresuje mieszanie produktów; brak zmian w indeksie |
| **P0** | C: deduplikacja i usunięcie wypełniaczy tabel w chunkerze (bez LLM) + reindeksacja przez `reindex_group.py` | 37% znaków to szum; zero ryzyka halucynacji |
| **P0** | Potwierdzenie na śladzie, skąd biorą się `[telefon]`/`[email]`/… (SB, anonimizacja zapytań) | w indeksie Raggera ich nie ma, więc analiza ich nie naprawi |
| **P1** | Pilotaż B (kontekst + wiersz→zdanie) z weryfikacją liczb na dokumencie wzorcowym i 1–2 dokumentach PKO | największy potencjał dla tabel (51% korpusu) |
| **P0** | Zapisać zasadę: domyślny upload bez zmian i bez LLM; analiza wyłącznie ręcznie, na całej grupie, osobnym jobem, z rollbackiem grupy do wersji domyślnej | decyzja właściciela; chroni dzisiejszy, działający przepływ |
| **P1** | `/estimate`, job asynchroniczny, podgląd, publikacja i rollback (kolekcja + alias) | warunek bezpiecznego przycisku w SimplyBocie |
| **P1** | Sesja dialogowa (D-148): backend sesji, plan, job, przegląd, publikacja, rollback (§3); UI w SimplyBocie równolegle wg kontraktu OpenAPI | decyzja właściciela; kontrakt `docs/api/analyze-reindex.openapi.yaml` |
| **P2** | Limity dobowe, raport zbiorczy w UI | po wyniku pilotażu |
| **P2** | Wariant A (notatki per produkt) | ryzyko zmniejsza przegląd człowieka (D-148): notatka jest operacją planu (`build_notes`) i nie trafia do indeksu bez jawnej akceptacji; domyślnie plan jej nie proponuje, dopóki pilotaż B nie pokaże potrzeby |

### Otwarte pytania do właściciela

1. Czy dopuszczasz wysyłanie treści dokumentów do zewnętrznego dostawcy LLM także dla danych prawdziwych klientów (dziś D-138:
   środowisko nieprodukcyjne)? Od tego zależy wybór modelu/dostawcy i retencja.
2. ~~Który model jako domyślny~~ — rozstrzygnięte (D-152): generator Gemini 3.8 Flash, weryfikator Haiku 5.5. Otwarte pozostają
   ewentualny budżet i limit dobowy.
3. Czy skala problemu znaczników anonimizacji ma być sprawdzona po stronie SimplyBota (zespół SB) — w Raggerze nie ma ich w indeksie?
4. Kto dokładnie może kliknąć przycisk: tylko właściciel grupy, czy też administrator Raggera; czy potrzebny jest drugi człowiek do publikacji
   (zasada czterech oczu) dla treści finansowej?
5. Źródło wartości `product`: katalog produktów SimplyBota (`SimplyBot/docs/products-catalog.md`) jako lista zamknięta — czy to
   jest kanoniczne źródło i kto je utrzymuje?
6. Progi sukcesu pilotażu (§4, pkt 5) — czy akceptujesz propozycję?
7. *(rozstrzygnięte w §3.4: opcja 1, tylko ręcznie; rollback jednym ruchem dla grupy)* Nowe dokumenty po analizie grupy: opcja 1 (tylko ręcznie, stary tryb do ponownego kliknięcia — rekomendowane), 2 (przycisk „Analizuj nowe”
   z kosztem tylko nowych) czy 3 (automatycznie, sprzeczne z obecną decyzją)? Czy rollback ma być jednym przyciskiem dla całej grupy (tak
   zaproponowano)?
8. Czy wariant A ma w ogóle zostać w planie, czy odrzucamy go ze względu na ryzyko treści finansowej?
