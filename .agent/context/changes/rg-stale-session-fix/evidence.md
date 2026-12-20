# Evidence

## Weryfikacja

- `uv run ruff check .` — PASS.
- `uv run ruff format --check .` — PASS (177 plików).
- `uv run mypy src` — PASS (73 pliki źródłowe).
- `uv run pytest -q` — PASS: 915 passed, 38 skipped.
- `npm run lint` — PASS.
- `npm run format:check` — PASS.
- `npm test` — PASS: 300 passed w 72 plikach (po poprawkach review).
- `npm run build` — PASS: TypeScript + Vite production build.
- Graft check — niedostępny (`Permission denied` lokalnego executable); użyto `rg`.

## Tabela regresji

| Test | Zachowanie | Łapana regresja | Zmiana, która go czerwieni |
|---|---|---|---|
| `test_stale_session_cookie_does_not_override_valid_bearer` | poprawny Bearer działa mimo starego cookie | cookie przesłania Bearer | wybór sesji przed nagłówkiem Authorization |
| `test_stale_session_cookie_is_cleared_on_unauthorized_response` | 401 czyści cookie i identyfikuje wygasłą sesję | trwałe 401 po starej sesji | brak `Set-Cookie`/nagłówka/kodu sesji |
| `http.test: clears stale session state...` | żądanie jest ponowione dokładnie raz | brak odzyskania po skasowaniu cookie | usunięcie retry albo zdarzenia |
| `http.test: does not loop...` | drugie 401 kończy próbę | nieskończona pętla retry | rekurencyjne ponawianie bez limitu |
| `useAuthSession.test` | stan zalogowania staje się anonimowy | UI nadal pokazuje zalogowanego użytkownika | brak obsługi zdarzenia sesji |
| `client.test: user-facing messages` | komunikaty nie pokazują kodów technicznych | `invalid_*` w UI | użycie `detail` bez mapowania |
| `ChatAnswerFeature user-facing copy` | brak UI-09/IDX-07 w widocznych etykietach | przeciek oznaczeń wewnętrznych | przywrócenie dawnych opisów |
| `conversation authentication errors: deleting` | DELETE mapuje wygasłą sesję | surowy kod w alercie po usuwaniu | pominięcie wspólnego mappera 401 |
| `SearchStageTrace` / diagnostyczny `ChatAnswerFeature` | identyfikatory są tylko w tooltipach | oznaczenia wewnętrzne w trybie diagnostycznym | użycie kodów jako widocznego tekstu |
