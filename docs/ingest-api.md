# Ragger — API indeksowania (projekt)

Status: projekt. W R0 powstaje minimalny wycinek (upload PDF → job → chunki, jeden
lokalny właściciel, bez `target`); pełne API to R5 (API-03, API-06, API-07, D-110). Decyzje: D-54–D-56,
D-58–D-61 w `docs/vision.md`. Kontrakt docelowo w OpenAPI generowanym przez
FastAPI. Ten dokument opisuje zachowanie.

## Zasady

- **Uwierzytelnienie:** sesja (UI) albo `X-API-Key` (aplikacje). Klucz ma
  zakres `read` / `write` i listę grup, do których może pisać (AUTH-06, R3).
- **Miejsce dokumentu (`target`):** `{"kind": "private"}` (katalog właściciela)
  albo `{"kind": "group", "group_ids": ["..."]}` (jedna lub kilka grup, do których
  wywołujący należy). Klucz API nie ma katalogu prywatnego, więc pisze tylko do
  grup.
- **Brak duplikatów:** dokument identyfikuje `doc_id`. Nowy plik o tej samej
  nazwie w tym samym `target` albo z tym samym `external_id` to **nowa wersja**
  istniejącego dokumentu (D-56). Identyczny hash treści oznacza brak zmian
  (`status: unchanged`).
- **Asynchronicznie:** każde wgranie tworzy job ingestu. Odpowiedź wraca od razu
  z `job_id`, a postęp jest dostępny przez polling albo SSE.
- **Idempotencja:** opcjonalny nagłówek `Idempotency-Key`. Powtórzone żądanie z
  tym samym kluczem zwraca ten sam wynik zamiast tworzyć nowe joby.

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
| `DELETE /v1/documents/{doc_id}?purge=true` | Trwałe usunięcie: plik, metadane, chunki (właściciel lub admin) | R5 |
| `GET /v1/jobs/{job_id}` · `GET /v1/jobs/{job_id}/events` (SSE) | Status i postęp ingestu (per plik w paczce) | R0 (wycinek) / R5 |
| `POST /v1/records` | Indeksowanie danych bez pliku: lista rekordów `{external_id, title, text, metadata}` (np. FAQ z aplikacji) | R5 |

### Przykład: kilka plików naraz do grupy

```http
POST /v1/documents
Content-Type: multipart/form-data
X-API-Key: rgr_…

files[]=@pko-toip-konto-za-zero.pdf
files[]=@pko-regulamin-kart.pdf
target={"kind":"group","group_ids":["pko-bp"]}
```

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

Błąd jednego pliku (np. nie-PDF albo uszkodzony; bez limitów rozmiaru, D-95) nie zatrzymuje reszty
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
