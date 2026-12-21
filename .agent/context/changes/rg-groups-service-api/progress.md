# Progress

- [x] Problem i kontekst zbadane
- [x] Decyzje i ryzyka zapisane (D-135 w docs/vision.md)
- [x] Implementacja (scope `groups`, /v1/groups, admin DELETE, kaskada, audyt `group_audit`)
- [x] Kontrakty i dokumentacja (/v1 1.4.0, CHANGELOG, openapi, docs/acl.md)
- [x] Weryfikacja: ruff, mypy, pełny pytest z Qdrant v1.16.3 na 127.0.0.1:26340 (kontener zatrzymany)
- [x] Implementation review: druga runda tą samą sesją (nie niezależna). Znaleziono i naprawiono:
  bootstrap klucza z env dostawałby `groups` (teraz read+write); błąd indeksu przy usuwaniu grupy
  nie kasuje już dokumentów (503, retry możliwy).
- [ ] PR
Uwaga: PR #273 też zajmuje /v1 1.4.0 — kto wejdzie drugi, merguje origin/main i podbija wersję.
