# Analizuj i reindeksuj (dawniej „Analizuj i indeksuj”) — analiza i rekomendacja

[← Strona główna](../index.md)

Status: **propozycja do decyzji właściciela** (2026-12-25). Dokument jest analizą — bez zmian w kodzie,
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
  (`POST /v1/documents` → ingest → chunking → indeks). Tryb specjalny to osobny job na grupie lub dokumencie, z powrotem do wersji
  z trybu domyślnego.
- Przycisk w SimplyBocie = jawna zgoda na koszt i reindeksację, praca jako job asynchroniczny z podglądem
  i możliwością wycofania.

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

## 3. Architektura rekomendowanego wariantu (B + C)

### Zasady: tryb opcjonalny na poziomie całej grupy, domyślna ścieżka bez zmian

Nazwa trybu: **„Analizuj i reindeksuj”** (w kodzie `analyze-reindex`). Działa na **całej grupie naraz** — wszystkie aktywne dokumenty
grupy są przetwarzane w jednym jobie. Nie ma wariantu per dokument (wyjątek techniczny: dokument bez treści/uszkodzony jest pomijany
i raportowany).

1. **Brak wywołań LLM w ingeście.** Worker ingestu (`ingest/worker.py`), `chunk_document` i kontrakt `POST /v1/documents` pozostają
   bez zmian; upload nigdy sam nie uruchamia trybu. Nie ma ustawienia „automatycznie po uploadzie”.
2. **Osobny job grupy** (`analyze_reindex_job`), startowany wyłącznie żądaniem `POST /v1/groups/{id}/analyze-reindex` po zgodzie na
   koszt całej grupy. Czyta gotowe chunki i pliki źródłowe z domyślnej ścieżki; nie modyfikuje ich.
3. **Dwie wersje indeksu grupy, jedna domyślna:** `default` (wynik zwykłego ingestu) jest zawsze zachowana i jest tym, co działa,
   dopóki właściciel świadomie nie opublikuje wyniku. Po publikacji grupa ma stan `analyzed` (z `analysis_id` i listą objętych `doc_id`).
4. **Powrót dla całej grupy w każdej chwili:** `rollback` przełącza grupę z powrotem na `default` jednym ruchem (alias kolekcji),
   bez ponownego ingestu i bez kosztu LLM. Wyłączenie funkcji (flaga `ANALYZE_REINDEX_ENABLED=false`, domyślnie wyłączona) = zachowanie
   dzisiejsze.
5. **Selektor wersji w wyszukiwaniu:** server-side wg stanu grupy; klient (SimplyBot) nie zmienia zapytań.

#### Dokumenty dodane do grupy po analizie

Domyślnie (wymóg właściciela): **nowy dokument jest indeksowany starym trybem** i pozostaje w wersji `default`, dopóki ktoś nie
uruchomi trybu na grupie ponownie. Wyszukiwanie w grupie `analyzed` obejmuje wtedy: dokumenty przeanalizowane (warstwa analizowana)
**oraz** nowe dokumenty ze starym indeksem (warstwa domyślna) — nic nie znika z wyników, jedynie nowe dokumenty nie mają wzbogacenia.
Nowa wersja pliku już przeanalizowanego dokumentu (`PUT /v1/documents/{doc_id}`, D-56) wraca do `default` (unieważnienie przez
`content_hash`), więc nigdy nie serwujemy analizy nieaktualnej treści. Raport grupy pokazuje „N dokumentów poza analizą”.

| Opcja | Co się dzieje z nowymi dokumentami | Plusy | Minusy |
|---|---|---|---|
| **1. Tylko ręcznie (rekomendowane)** | stary tryb; grupa pokazuje „N nowych poza analizą”; kolejne kliknięcie przetwarza całą grupę | zgodne z decyzją właściciela, brak niespodziewanych kosztów | nowe dokumenty gorzej wyszukiwane do czasu ponownego kliknięcia |
| 2. Ręcznie + przyrost | przycisk „Analizuj nowe (N)” liczy koszt tylko dla nowych dokumentów; nadal ręczny i za zgodą | niższy koszt kolejnych przebiegów | to druga ścieżka do utrzymania; granica „całej grupy” się rozmywa (wymaga decyzji właściciela) |
| 3. Automatycznie po uploadzie | analiza uruchamia się po każdym uploadzie w grupie `analyzed` | spójna jakość | **sprzeczne z zasadą „domyślnie stary tryb”** i z jawną zgodą na koszt; niezalecane |

### Endpointy (propozycja, nic nie wdrożono)

| Endpoint | Działanie |
|---|---|
| `POST /v1/groups/{id}/analyze-reindex/estimate` | dry-run **dla całej grupy**: liczba dokumentów/chunków/tokenów, **szacowany koszt (zakres) i czas** dla wybranego modelu; bez wywołań LLM |
| `POST /v1/groups/{id}/analyze-reindex` | start joba na całej grupie; wymaga `confirm_cost_usd` ≥ szacunek (jawna zgoda), opcjonalnie `steps` (`clean`, `context`, `tables`, `metadata`) → `202` + `job_id`; druga równoległa analiza tej grupy → 409 |
| `GET /v1/analyze-reindex/jobs/{job_id}` (+ SSE `/events`) | status, postęp per dokument, poniesiony koszt, ostrzeżenia |
| `GET /v1/analyze-reindex/jobs/{job_id}/report` | raport: co poprawiono, co odrzuciła weryfikacja, co wymaga uwagi; **podgląd przed/po** na próbce chunków |
| `POST /v1/analyze-reindex/jobs/{job_id}/publish` | atomowe przełączenie **całej grupy** na wynik; do tego momentu wyszukiwanie używa wersji domyślnej |
| `POST /v1/groups/{id}/analyze-reindex/rollback` | powrót całej grupy do wersji z trybu domyślnego |
| `DELETE /v1/analyze-reindex/jobs/{job_id}` | anulowanie / usunięcie niepublikowanego wyniku |

Zgodnie z `docs/api/versioning.md` zmiany byłyby addytywne (nowe ścieżki, nowe pole `context` w chunku), wersja kontraktu 3.3.0.

### Wersjonowanie domyślna vs analizowana

- Wersja domyślna (wynik zwykłego ingestu) jest **zawsze zachowana** i nigdy nadpisywana przez tryb analizy.
- Surowy dokument i jego chunki z ingestu pozostają **niezmienne** (`doc_id`, plik źródłowy, `content_hash`).
- Wynik analizy grupy to osobna **wersja indeksu** (`analysis_id`) w payloadzie punktów Qdrant (pola `context`, `row_sentences`, `analysis_id`)
  albo osobna kolekcja przełączana aliasem (mechanizm aliasu już istnieje: `qdrant_collection_alias`, `docs/qdrant-restore.md`).
  Rekomendacja: **nowa kolekcja + przełączenie aliasu** — rollback to zmiana aliasu, bez kasowania danych.
- Przed publikacją snapshot Qdrant (`docs/qdrant-restore.md`).

### Uprawnienia i zgoda

- Kto: **właściciel/administrator grupy** (rola z `memberships`) albo admin Raggera; klucz API ze scope `analyze_reindex` (nowy, domyślnie wyłączony);
  zwykły członek grupy z `read`/`write` nie może. Cudza grupa → 404/403 jak w ACL (`docs/acl.md`).
- Zgoda: przycisk w SimplyBocie najpierw woła `/estimate` i pokazuje okno: „Przeanalizuję całą grupę: 12 dokumentów (81 stron). Szacowany koszt
  0,3–1,2 USD, czas ok. 8 min. Wynik zobaczysz przed publikacją.” Dopiero potwierdzenie wysyła `/analyze-reindex` z `confirm_cost_usd`.
  Zgodnie z zasadami projektu zgoda jest egzekwowana **po stronie serwera** (brak potwierdzenia → 422), nie tylko w UI.
- Treść dokumentów idzie do zewnętrznego dostawcy LLM — to przetwarzanie danych klienta; przed użyciem na prawdziwych danych
  wymaga zgody właściciela i sprawdzenia ustawień retencji dostawcy (zob. D-138: dziś środowisko nieprodukcyjne).

### Limity kosztów

- Twardy limit joba (`max_cost_usd`, domyślnie np. 5 USD) — job zatrzymuje się i raportuje, nie kontynuuje „po cichu”.
- Limit dobowy na grupę/klucz (wykorzystać `spend.py`, który już zapisuje koszt na koncie klucza; dziś mierzy tylko ścieżki wyszukiwania —
  trzeba dodać ścieżkę analizy grupy).
- Brak automatycznych ponowień poza 1 retry per wywołanie; ponowienie całego joba tylko ręcznie.
- Idempotencja: ten sam `content_hash` + ta sama wersja promptu/modelu = wynik z cache’u (bez ponownej opłaty).

### Langfuse

Zgodnie z `docs/ops/langfuse-guide.md`: jeden ślad na job, span na dokument i na etap (`context`, `tables`, `verify`), pola: model, tokeny,
koszt, wynik weryfikacji. Treść dokumentów w śladach podlega D-138 (obecnie dozwolona w środowisku nieprodukcyjnym); przed produkcją
trzeba wrócić do metadanych technicznych.

### Co widzi użytkownik w SimplyBocie

1. Przycisk **„Analizuj i reindeksuj”** przy grupie (widoczny tylko dla uprawnionych).
2. Okno zgody z kosztem i czasem (z `/estimate`).
3. Pasek postępu (SSE) z liczbą dokumentów.
4. Raport: „Poprawiono: 214 tabel, usunięto 111 duplikatów, przypisano produkt 118/121. Wymaga uwagi: 3 dokumenty (krzaczki po OCR),
   9 zdań z tabel odrzuconych przez weryfikację”.
5. Podgląd 10 przykładowych zmian i przyciski **Publikuj / Odrzuć**; po publikacji **Cofnij**.

### Diagram przepływu

Źródło diagramu to mermaid (skill Archify jest dostępny, ale edytowalne źródło + zwalidowany HTML warto zrobić dopiero
przy wdrożeniu, gdy kontrakt się ustabilizuje).

```mermaid
sequenceDiagram
    actor U as Właściciel grupy (SimplyBot)
    participant SB as SimplyBot
    participant R as Ragger API
    participant J as Job analizy grupy (worker)
    participant L as LLM (OpenRouter)
    participant Q as Qdrant (nowa kolekcja)

    U->>SB: klik „Analizuj i reindeksuj” (cała grupa)
    SB->>R: POST /v1/groups/{id}/analyze-reindex/estimate
    R-->>SB: koszt, czas, liczba dokumentów
    SB->>U: okno zgody (koszt i czas)
    U->>SB: potwierdzenie
    SB->>R: POST /v1/groups/{id}/analyze-reindex (confirm_cost_usd)
    R-->>SB: 202 job_id
    R->>J: kolejka
    loop dokument
        J->>J: czyszczenie (bez LLM)
        J->>L: kontekst chunków, wiersz→zdanie
        L-->>J: wynik
        J->>J: weryfikacja (liczby, cytaty, sędzia)
        J->>Q: zapis do nowej kolekcji
    end
    J-->>R: raport, koszt, ostrzeżenia
    SB->>R: GET .../jobs/{job_id}/report (podgląd przed/po)
    U->>SB: Publikuj
    SB->>R: POST .../publish
    R->>Q: przełączenie aliasu
    Note over R,Q: rollback = powrót aliasu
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
| **P2** | Przycisk w SimplyBocie, scope `analyze_reindex`, limity dobowe, raport w UI | po wyniku pilotażu |
| **P2** | Wariant A (notatki per produkt) | najwyższe ryzyko i zmiana kontraktu; rozważyć dopiero, gdy B nie wystarczy dla pytań porównawczych |

### Otwarte pytania do właściciela

1. Czy dopuszczasz wysyłanie treści dokumentów do zewnętrznego dostawcy LLM także dla danych prawdziwych klientów (dziś D-138:
   środowisko nieprodukcyjne)? Od tego zależy wybór modelu/dostawcy i retencja.
2. Który model jako domyślny: Gemini 3.8 Flash (już używany, ≈8–10 USD na korpus) czy Haiku 5.5 (≈1 USD) — decyduje pilotaż,
   ale potrzebny jest ewentualny budżet i limit dobowy.
3. Czy skala problemu znaczników anonimizacji ma być sprawdzona po stronie SimplyBota (zespół SB) — w Raggerze nie ma ich w indeksie?
4. Kto dokładnie może kliknąć przycisk: tylko właściciel grupy, czy też administrator Raggera; czy potrzebny jest drugi człowiek do publikacji
   (zasada czterech oczu) dla treści finansowej?
5. Źródło wartości `product`: katalog produktów SimplyBota (`SimplyBot/docs/products-catalog.md`) jako lista zamknięta — czy to
   jest kanoniczne źródło i kto je utrzymuje?
6. Progi sukcesu pilotażu (§4, pkt 5) — czy akceptujesz propozycję?
7. Nowe dokumenty po analizie grupy: opcja 1 (tylko ręcznie, stary tryb do ponownego kliknięcia — rekomendowane), 2 (przycisk „Analizuj nowe”
   z kosztem tylko nowych) czy 3 (automatycznie, sprzeczne z obecną decyzją)? Czy rollback ma być jednym przyciskiem dla całej grupy (tak
   zaproponowano)?
8. Czy wariant A ma w ogóle zostać w planie, czy odrzucamy go ze względu na ryzyko treści finansowej?
