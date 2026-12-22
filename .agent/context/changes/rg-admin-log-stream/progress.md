# RG-admin-log-stream

Decyzja: D-139. #244 zmergowany; `origin/main` wmergowany 2026-12-22 (kontrakt 2.4.0).

- [x] Bufor, middleware, endpointy, scope `logs`, plik JSONL.
- [x] Testy, kontrakt 2.4.0, dokumentacja.
- [x] Format zgodny z konsolą SimplyBota (`log_sources.py`, PR SimplyBot #275); niezweryfikowany na żywo.
- [x] Weryfikacja: ruff, mypy, pytest 1061 passed, 5 skipped (własny Qdrant).
- [x] Przegląd: drugi przebieg w tej samej sesji, nie niezależny. Znane ograniczenia: `docs/ops/log-console.md`.
- [ ] Diagram architektury nieaktualizowany (nowe dwa endpointy w istniejącym backendzie).
