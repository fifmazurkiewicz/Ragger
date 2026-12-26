# Ragger — API indeksowania

Status: obowiązuje (sync H0, 2026-12-06). Na `main` po F1–F5: upload PDF lub DOCX (D-134) → job →
chunki, `target`/`group_id` (F1), ACL (F2), katalog z filtrem `target=my|group`.
Pozostaje z R5/ING-09: `external_id` przy uploadzie, przywrócenie z kosza przez
POST, historia wersji w UI-08; `POST /v1/records` bez `target`/grup (znana luka w
`docs/acl.md`). Decyzje: D-54–D-56, D-58–D-61 w `docs/vision.md`. Kontrakt w
OpenAPI generowanym przez FastAPI.

## Zasady

- **Uwierzytelnienie:** sesja (UI) albo `Authorization: Bearer <klucz>`
  (aplikacje). Klucz ma zakres `read` / `write` i listę grup (AUTH-06, R3).
- **Dostęp (ACL):** sesja widzi swój katalog prywatny + grupy członkostw, klucz API
  tylko grupy klucza; cudzy dokument i jego joby → 404 `not_found`, zapis do cudzej
  grupy → 403 `target_forbidden` + log `forbidden_group`. Kanonicznie:
  `docs/acl.md`.
- **Czyszczenie chunków (D-143):** znaczniki obrazów (`<!-- image -->`) są usuwane, chunki prawie puste (<20 znaków słownych) dołączane do sąsiedniego chunku tej samej sekcji, akapity z krzaczkami odrzucane; ostrzeżenie `garbled_chunks_dropped:count=N:pages=…` jest w `trace.steps[chunking].warnings`. Reindeksacja istniejącej grupy: `backend/scripts/reindex_group.py`.
- **OCR uszkodzonej warstwy tekstu (D-144):** gdy chunker odrzucił ≥10 akapitów z krzaczkami i stanowią one ≥10% akapitów dokumentu, PDF jest parsowany ponownie z OCR (Docling `replace_broken_text_layer`: OCR tylko stron z uszkodzoną warstwą, RapidOCR/torch, język polski; zdrowe strony zachowują tekst z PDF). Wynik jest użyty, gdy zachowuje więcej tekstu; w przeciwnym razie zostaje pierwszy. Ślad: dodatkowy krok `parsing` oraz ostrzeżenie w `chunking` — `ocr_repair_used|discarded:garbled_paragraphs=N/M:share=P%:chunks=a->b:chars=x->y` albo `ocr_repair_failed:…` (błąd OCR nie przerywa ingestu). Wyłączenie: `INGEST_OCR_REPAIR=false`. Pierwsze użycie pobiera modele RapidOCR (wymaga sieci). Reindeksacja wybranych dokumentów: `reindex_group.py --doc-id <uuid> [--doc-id …] --apply`. **Wymuszenie OCR (D-144):** `reindex_group.py --doc-id <uuid> --force-ocr --apply` uruchamia naprawę OCR niezależnie od progu (i od `INGEST_OCR_REPAIR`) dla dokumentów poniżej 10% uszkodzonych akapitów; wynik nadal jest użyty tylko, gdy zachowuje więcej tekstu. Wymuszenie to parametr `IngestWorker.enqueue(job_id, force_ocr=True)` — API i zwykły ingest bez zmian. Ślad: `ocr_repair_used|discarded|failed:…:forced=1`.
- **Grupa obowiązkowa (D-142):** dokument bez żadnej grupy jest odrzucany —
  `422 group_required` (upload bez `target` od klucza bez grup, `/v1/records`,
  restore dokumentu bez grupy). Start backendu loguje WARNING z `doc_id` aktywnych
  dokumentów bez grupy; usuwa je wyłącznie właściciel.
- **Miejsce dokumentu (`target`, zaimplementowane w F1 na `POST /v1/documents`):**
  pole formularza `target` albo skrót `group_id` (nie oba naraz → 422):
  - `owner` (alias `private`, JSON `{"kind": "private"}`) — prywatny katalog
    wywołującego. Sesja użytkownika zapisuje dokument w zakresie `user:<user_id>`,
    który ma tylko jej principal (sesja tego użytkownika); lokalne R0 bez
    uwierzytelnienia — właściciel `local`. **Klucz API nie ma katalogu
    prywatnego:** `target=owner` → 403 `target_forbidden`.
  - `group:<group_id>`, `group_id=<group_id>` albo JSON
    `{"kind": "group", "group_ids": ["..."]}` — jedna lub kilka grup, do których
    wywołujący należy; grupa spoza członkostwa → 403 `target_forbidden`.
  - Brak `target` — zachowanie sprzed F1 (kompatybilność wsteczna): sesja i klucz
    API zapisują do **wszystkich** swoich grup, lokalne R0 do `local` bez grup.
  - Wybrane grupy trafiają do `documents.group_ids` i do payloadu `group_ids`
    każdego punktu Qdrant; wyszukiwanie, odpowiedź i katalog filtrują po nich
    (owner **lub** przecięcie grup). `owner_id` w payloadzie pozostaje
    serwerowym `local` (R0, jeden najemca) — prywatność użytkownika daje zakres
    `user:<user_id>`, a nie `owner_id`. Decyzja: mniejsza zmiana niż przepięcie
    wszystkich zapytań katalogu/kosza z `owner_id = local` na per-user; ID grup to
    UUID albo slug `[a-z0-9-]`, więc prefiks `user:` nie koliduje z grupą.
  - Przykład SimplyBot (klucz `write` z grupą `simplybot`):
    `group_id=simplybot` albo `target=group:simplybot`.
- **Brak duplikatów:** dokument identyfikuje `doc_id`. Nowy plik o tej samej
  nazwie w tym samym `target` albo z tym samym `external_id` to **nowa wersja**
  istniejącego dokumentu (D-56). Identyczny hash treści oznacza brak zmian
  (`status: unchanged`). „Ten sam `target`” = ten sam zbiór grup dokumentu (F1);
  ta sama nazwa w innym miejscu tworzy osobny dokument. `external_id` — R5.
- **Asynchronicznie:** każde wgranie tworzy job ingestu. Odpowiedź wraca od razu
  z `job_id`, a postęp jest dostępny przez polling albo SSE.
- **Idempotencja:** opcjonalny nagłówek `Idempotency-Key`. Powtórzone żądanie z
  tym samym kluczem zwraca ten sam wynik zamiast tworzyć nowe joby. Jawny
  `target`/`group_id` wchodzi do odcisku żądania: te same pliki do innego miejsca
  z tym samym kluczem → 422 `idempotency_key_reuse`.

## Endpointy

| Metoda i ścieżka | Do czego | Zakres |
|---|---|---|
| `POST /v1/documents` | Wgranie **jednego lub wielu plików** naraz (multipart, pole `files[]`) + `target` + opcjonalnie `external_id` per plik | R0 (wycinek) / R5 |
| `PUT /v1/documents/{doc_id}` | Nowa wersja konkretnego dokumentu („Zastąp nową wersją”) | R5 |
| `GET /v1/documents` | Katalog: dokumenty własne i grup wywołującego (admin: wszystkie); filtry `target`, `status`, `q`, `include_deleted` | R5 |
| `GET /v1/documents/{doc_id}` | Metadane, bieżąca wersja, historia wersji | R5 |
| `GET /v1/documents/{doc_id}/chunks` | Chunki bieżącej wersji: strona, sekcja, typ, tokeny, lematy, tekst | R0 (wycinek) / R5 |
| `GET /v1/documents/{doc_id}/ingest` | Ślad kroków ostatniego ingestu (D-53) | R5 |
| `DELETE /v1/documents/{doc_id}` | Przeniesienie do **kosza** (natychmiast znika z wyszukiwania) | R5 |
| `POST /v1/documents/{doc_id}/restore` | Przywrócenie z kosza bez ponownego ingestu | R5 |
| `DELETE /v1/documents/{doc_id}/groups/{group_id}` | Odpięcie dokumentu od jednej grupy (rejestr + indeks); ostatniej grupy nie wolno: `409 last_group` (wtedy `DELETE` dokumentu) | R5 |
| `DELETE /v1/documents/{doc_id}?purge=true` | Trwałe usunięcie: plik, metadane, chunki (właściciel lub admin) | R5 |
| `GET /v1/jobs/{job_id}` · `GET /v1/jobs/{job_id}/events` (SSE) | Status i postęp ingestu (per plik w paczce) | R0 (wycinek) / R5 |
| `POST /v1/records` | Indeksowanie danych bez pliku: lista rekordów `{external_id, title, text, metadata}` (np. FAQ z aplikacji) | R5 |

### Przykład: kilka plików naraz do grupy

```http
POST /v1/documents
Content-Type: multipart/form-data
Authorization: Bearer rgr_…

files[]=@pko-toip-konto-za-zero.pdf
files[]=@pko-regulamin-kart.pdf
target=group:pko-bp
```

Równoważnie: `group_id=pko-bp` albo `target={"kind":"group","group_ids":["pko-bp"]}`.

```json
{
  "batch_id": "bat_01…",
  "items": [
    {"filename": "pko-toip-konto-za-zero.pdf", "doc_id": "doc_7f…", "version": 1, "status": "queued", "job_id": "job_a1…"},
    {"filename": "pko-regulamin-kart.pdf", "doc_id": "doc_2c…", "version": 3, "status": "queued", "job_id": "job_b2…", "replaces_version": 2},
    {"filename": "pko-oprocentowanie-lokat.pdf", "doc_id": "doc_9d…", "version": 4, "status": "unchanged"}
  ]
}
```

Błąd jednego pliku (np. nie-PDF/nie-DOCX, makro, zaszyfrowany albo uszkodzony; bez limitów rozmiaru, D-95; DOCX ma tylko limit rozpakowania wobec zip-bomby, D-134) nie zatrzymuje reszty
paczki: ten plik dostaje `status: rejected` z powodem.

### Filtrowanie katalogu

`GET /v1/documents?target=my` zwraca prywatne dokumenty zalogowanego użytkownika.
W trybie lokalnym obejmuje dokumenty właściciela `local` bez przypisanej grupy.
Dla klucza API zwraca `200` z pustą listą. `target=group` zwraca dokumenty
grupowe widoczne zgodnie z ACL wywołującego. Pominięcie `target` zwraca oba
widoki. Każdy z nich można zawęzić przez `status` i `q`, a przez
`include_deleted=true` także uwzględnić kosz. Nieznana wartość `target` daje `422`.

## Kosz (30 dni)

- `DELETE` ustawia `deleted_at` i oznacza chunki w Qdrant. Filtr wyszukiwania je
  pomija, więc dokument natychmiast przestaje pojawiać się w odpowiedziach.
- Błąd indeksu przy usuwaniu, przywracaniu lub purge to `503 index_unavailable`:
  stan w rejestrze wraca do poprzedniego (kosz) albo wiersz zostaje (purge), więc
  ponowienie jest bezpieczne i dokument nie jest „usunięty”, a nadal wyszukiwalny.
- Dokument przeniesiony do kosza w trakcie indeksowania nie staje się wyszukiwalny:
  zadanie sprawdza kosz przed zapisem i po nim, sprząta zapisane punkty i kończy się
  jako `failed/cancelled`.
- Usunięcie anuluje aktywne sesje „Analizuj i reindeksuj” tego dokumentu (zakres
  dokumentu); `purge` usuwa też punkty warstwy analizy (ukryte i opublikowane).
- W katalogu dokument widać w zakładce „Kosz” (`include_deleted=true`) z datą
  trwałego usunięcia.
- Codzienne sprzątanie trwale usuwa dokumenty starsze niż 30 dni z kosza: plik,
  metadane i chunki.
- Nowa wersja dokumentu z kosza przywraca go i podmienia treść.
- Golden case'y wskazujące na dokument w koszu albo usunięty są oznaczane do
  przeglądu (QA-19).

## Uprawnienia

| Akcja | Właściciel (prywatny) | Członek grupy | Admin | Klucz API (`write`, grupa) |
|---|---|---|---|---|
| Wgranie / nowa wersja | ✓ | ✓ (do swoich grup) | ✓ | ✓ (do grup klucza) |
| Podgląd w katalogu | ✓ | ✓ | ✓ (wszystko) | ✓ (grupy klucza) |
| Do kosza / przywrócenie | ✓ | ✓ (dokumenty grupy) | ✓ | ✓ (grupy klucza) |
| Trwałe usunięcie | ✓ | — | ✓ | — |

## Metadane dokumentu (RG-METADATA-FILTERS)

`POST /v1/documents` przyjmuje opcjonalne pole formularza `metadata` (JSON): klucze `product` i `doc_type`,
wartości to slugi `^[a-z0-9][a-z0-9_.-]{0,63}$` (np. `{"product": "pko_konto_za_zero", "doc_type": "tabela-oplat"}`).
Nieznany klucz lub zła wartość = `422 validation_error`, nic nie jest zapisane. Metadane są przypisywane do
dokumentu (nowa wersja istniejącego dokumentu z `metadata` je nadpisuje) i po indeksowaniu trafiają do payloadu
chunków. Dla dokumentów już zaindeksowanych: `ragger-admin corpus set-metadata --doc DOC_ID [--product SLUG] [--doc-type SLUG]`
(tylko payload, bez ponownego embeddingu).

### Tytuł i źródło z manifestu banku (RG-manifest-titles)

Tytuł dokumentu pochodzi z linku na stronie banku, czyli z `dane/PKOBP/manifest.yaml` (pola `title`, `url`,
`source_page`, `effective_from`, `sha256` każdego pliku). Dopasowanie po `sha256` = `documents.content_hash`.
Treść dokumentu **nie** służy do zgadywania tytułu.

- Istniejące dokumenty: `ragger-admin corpus import-manifest --manifest PATH [--dry-run]`. Ustawia `title`
  (SQLite + payload Qdrant) i addytywnie dopisuje do metadanych `source_url`, `source_page`, `effective_from`
  (bez ponownego embeddingu; istniejące `product`/`doc_type` zostają). Idempotentne. Raport: dopasowane
  (zaktualizowane / już aktualne), wpisy manifestu bez dokumentu, oraz lista dokumentów bez wpisu w manifeście
  (np. testowe `ingest-ci`), które zostają bez zmian.
- Nowe wgrania: gdy ustawiono `RAGGER_MANIFEST_PATH`, upload (`POST /v1/documents`) o znanym `sha256` bierze
  tytuł i metadane źródła z manifestu. Bez ustawienia lub bez wpisu: tytuł jak niżej.
- Fallback (dokument bez wpisu w manifeście): metadane PDF/DOCX (`Title`), a na końcu uczłowieczona nazwa pliku
  (`-`→spacja, `--`→` — `, wielka pierwsza litera; polskie znaki nie są zgadywane).
  `ragger-admin corpus backfill-titles [--dry-run]` poprawia tylko tytuły będące jeszcze surowym slugiem
  (metadane pliku, potem nazwa pliku); heurystyka „tytuł z treści” została usunięta.
- `/v1/search` (`results[].title`, `results[].source_url`) i `/v1/answer` (`sources[]`) zwracają tytuł i link
  do oryginału (kontrakt 2.2.0).

### Operacje na korpusie (RG-corpus-ops)

- **Prefiks produktu w tytule.** Dla ogólnych tekstów linków (`Ogólne Warunki Ubezpieczenia`, `Informacja o
  produkcie ubezpieczeniowym`, `Dokument dot. opłat`, `Karta produktu`, `Regulamin`, `Ważne informacje`, tytuły
  powtarzające się w manifeście; krótkie, ≤ 8 słów) `import-manifest` dopisuje z przodu produkt:
  `<Produkt> — <tekst linku>`, a `Ogólne Warunki Ubezpieczenia` skraca do `OWU` (np. `Ubezpieczenie turystyczne —
  OWU`). Produkt: pole `product` wpisu, wpis w pliku `--products` (slug → nazwa, wzór `docs/ops/corpus-products.yaml`),
  inaczej uczłowieczony ostatni człon `source_page` (bez polskich znaków), a dla stron spoza `produkty/*` prefiks
  nazwy pliku, o ile krótszy niż 30 znaków (dłuższe są obcięte i nie są używane). Tytuł, który już zawiera nazwę
  produktu, i pozostałe tytuły zostają bez zmian. Efekt widać w `--dry-run`.
- `ragger-admin corpus purge --doc ID [--doc ID …] [--dry-run]`: trwałe usunięcie dokumentu (SQLite, chunki
  Qdrant, zapisany plik; reuse `purge_document`). Słownik BM25 jest wspólny dla korpusu (bez danych per
  dokument), więc nie wymaga czyszczenia. Nieznane ID = błąd bez żadnych zmian; niedostępny indeks = dokument
  zostaje (można powtórzyć).
- `ragger-admin corpus refetch-manifest --manifest M [--file PATH …] [--products FILE] [--dry-run]`: dla wpisów
  manifestu bez dokumentu o tym sha256 pobiera PDF z `url` (limit 50 MiB, timeout, nagłówek `%PDF`, walidacja
  uploadu), indeksuje go jako nową wersję istniejącego dokumentu o tej nazwie pliku (grupy i metadane zostają,
  tytuł i źródło z manifestu), zapisuje plik pod ścieżką wpisu i aktualizuje `sha256`/`bytes` w manifeście
  (kopia `manifest.yaml.bak`). Bez istniejącego dokumentu wpis jest tylko raportowany. Embedding to płatne
  wywołanie OpenRouter (`OPENROUTER_API_KEY` w kontenerze).

Uruchomienie w kontenerze: manifest nie jest zamontowany w `backend` (jest tylko `./bench:/bench`). Jednorazowo:
`docker compose -p ragger-local cp dane/PKOBP/manifest.yaml backend:/tmp/manifest.yaml`, potem
`docker compose -p ragger-local exec -T backend /app/.venv/bin/ragger-admin corpus import-manifest --manifest /tmp/manifest.yaml --dry-run`
(i bez `--dry-run`). Dla stałego użycia `RAGGER_MANIFEST_PATH` wskaż zamontowany plik (np. wolumen `./dane:/dane:ro`).

Klient filtruje w `POST /v1/search` i `/v1/answer`: `scope.metadata`, np. `{"scope": {"metadata": {"product": "pko_konto_za_zero"}}}`.
Filtr jest łączony przez AND z ACL i resztą `scope`: **zawęża, nigdy nie rozszerza dostępu**. Dokumenty bez metadanych
nie pasują do filtra. Nieznany klucz/zła wartość = `400 invalid_scope`.
