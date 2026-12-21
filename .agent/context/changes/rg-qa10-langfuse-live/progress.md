# Postęp

- [x] Potwierdzono bazę PR #236 i zakres karty.
- [x] Sprawdzono wymagania, baseline, smoke i istniejące testy.
- [x] Launcher i receptura.
- [x] Testy/lint/typy.
- [ ] Live smoke i porównanie baseline — BLOCKED: brak lokalnych kluczy Langfuse.
- [x] Implementation review — APPROVE WITH EXTERNAL BLOCKER; przegląd nie był niezależny.
- [ ] Commit, push, PR i CI.

## Wznowienie 2026-12-21

- [x] Scalono `origin/main` (kontrakt 2.1.0).
- [x] Ślady backendu: legacy ingestion (wyłączone w Cloud 2026-11-16) → OTLP/HTTP; bez treści (D-137).
- [x] Poprawiony parser ścieżki raportu w skrypcie (ćwiczenie z atrapą `uv`); domyślny decyder w nazwie eksperymentu.
- [ ] Live smoke — u właściciela (`docs/eval/langfuse-live-smoke.md`). Niesprawdzone na żywo: Basic auth na OTLP,
  mapowanie atrybutów w UI.

## 2026-12-22

- [x] D-138: pełna treść w śladach, `session.id`/`user.id`, tag aplikacji; D-137 cofnięta.
- [x] Backend: ruff, mypy, pytest 1001 passed, 5 skipped (własny Qdrant, usunięty). Przegląd: drugi przebieg, nie niezależny.
