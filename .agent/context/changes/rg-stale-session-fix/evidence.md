# Evidence

## Weryfikacja

- `uv run ruff check .` — PASS.
- `uv run ruff format --check .` — PASS (177 plików).
- `uv run mypy src` — PASS (73 pliki źródłowe).
- `.venv/bin/pytest -q` — PASS: 918 passed, 38 skipped (po uzupełnieniu admin-session).
- `npm run lint` — PASS.
- `npm run format:check` — PASS.
- `npm test` — PASS: 302 passed w 72 plikach (po uzupełnieniu admin-session).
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
| `test_dev_admin_session_searches_with_full_access` | admin cookie działa w Search bez cleanupu | 401 lub filtr ACL admina | nierozpoznanie `admin_session_secret` |
| `test_dev_admin_session_can_list_conversations_without_cookie_cleanup` | admin cookie działa w Rozmowach | wylogowanie admina przy liście rozmów | oznaczenie prawidłowego cookie jako stale |
| `test_wrong_dev_admin_secret_is_stale_session` | zły sekret nadal jest usuwany | pozostawienie nieprawidłowego cookie | uznanie dowolnego cookie za admina |
| `test_admin_principal_has_no_acl_filter` | Qdrant nie ogranicza pełnego admina owner/group | pozorny 200 z pustymi wynikami | zastosowanie zwykłego filtra ACL |
| `me preserves full-access admin status` / `AccountFeature` | UI rozpoznaje pełnego admina | „Niezalogowany” mimo ważnej sesji | utrata pola `access: full` |
| `AccountFeature: full access for dev administrator` | login/logout admina odświeża globalny stan bez reloadu | nieaktualny status w Search/Answer/Rozmowach | brak zdarzenia lub ponownego `/v1/auth/me` |
