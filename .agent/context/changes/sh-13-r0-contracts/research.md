# Fakty — 2026-11-29

- git pull: Already up to date; branch feat/r0-search, początkowo czysty.
- Backend: Python 3.12, FastAPI, Pydantic settings; pytest/ruff/mypy strict.
  Brak implementacji ingest/search (backend/pyproject.toml, src/ragger).
- ADR 0001 i D-112–D-115 potwierdzają SSE, pozycje etapów, ACL i 403+log.
- docs/ingest-api.md oddziela minimalny R0 od wersjonowania/kosza R5.
- docs/testing-strategy.md wymaga prawdziwego Qdrant dla ACL w R0.
- Graft check: sandbox ENOTFOUND; ponowienie poza sandboxem Permission denied.
  Zastosowano focused rg i odczyty wymienionych przez właściciela dokumentów.
- Nie wykonano płatnych wywołań ani badań zewnętrznych; konfiguracja Qdrant
  w specyfikacji wynika z zadania, weryfikacja oficjalnej dokumentacji należy
  do planowania kontraktu po akceptacji specyfikacji.
