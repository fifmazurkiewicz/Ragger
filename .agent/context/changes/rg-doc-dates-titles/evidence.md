# RG-doc-dates-titles — evidence

## Źródła

- zgłoszenie właściciela RG-doc-dates-titles;
- `docs/testing-strategy.md` (katalog UI i kontrakty);
- `docs/api/search.openapi.yaml`, `docs/api/ingest.openapi.yaml`;
- istniejące testy katalogu, wersjonowania, DOCX i wyszukiwania.

## Weryfikacja

- backend statycznie: `ruff check`, `ruff format --check`, `mypy src` — PASS;
- backend bez integracji: 956 PASS, 5 skipped; jeden strażnik semver poprawiony,
  następnie jego pakiet 20 PASS;
- Qdrant `qdrant/qdrant:v1.16.3`, `127.0.0.1:26342`: 39 PASS, 4 skipped;
  kontener zatrzymany i usunięty po teście;
- frontend: 72 pliki / 304 testy PASS; build, lint, format PASS;
- `git diff --check` — PASS.

## Tabela regresji

| Test | Zachowanie | Chroniona regresja |
|---|---|---|
| `test_document_titles.py` | PDF/DOCX metadata i bezpieczny fallback | slug/stem mimo czytelnego tytułu; ścieżka w tytule |
| `test_get_document_metadata` | list/detail mają tytuł i daty ISO | brak dat dla sortowania klienta |
| `test_catalog_lists_active_and_respects_trash` | zapisany tytuł trafia do chunków | search odzyskuje techniczny stem |
| `ResultsList.test.tsx` | UI renderuje `Fragment.title`, nie `source.label` | frontend pokazuje slug |
| `test_v1_compat.py` / governance | addytywne 2.1.0 jest dozwolone i opisane | fałszywa blokada minor release albo niejawny dryf kontraktu |
