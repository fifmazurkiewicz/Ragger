# Postęp IDX-02 + ING-04

- [x] Kontekst/kontrakty i research; Graft niedostępny (Permission denied).
- [x] Specyfikacja, decyzje i plan: zaakceptowane przez koordynatora.
- [x] Plan review: approve, kryteria i scenariusze pokryte planem.
- [x] Testy red → implementacja → green (59 PASS z Qdrant).
- [x] Smoke <0.20 USD, dokumentacja i diagram (Archify wszystkie gates PASS).
- [x] Implementation-review approve, final checks 59 PASS, lint/mypy/build PASS.
- [x] Commit i push wyłącznie feat/r0-search.
- [ ] CI: **Blocked** — backend/frontend/bench PASS; Gitleaks wykrywa 3 pozycje
  w obcej gałęzi feat/r0-qa24 (commit 5ff5a537), poza historią tego zadania.

Uwaga procesowa: uv add zależności wykonano przed zapisaniem artefaktów planu;
zakres zależności wynikał bezpośrednio z zatwierdzonego zadania. Kod produktu
nie był jeszcze zmieniany.

Smoke PASS: 309 tokenów, usage.cost 0.00000309 USD (łącznie), 4 requests.
Niezależny reviewer `/root/review_idx02`: approve kodu, 19 nowych testów PASS.
Po review wzmocniono guard o UDP/DNS i dodano test odmowy OpenRouter również
z integration markerem; final 59 PASS. Diagram wszystkie gates PASS.
Re-review fda612c: approve, 20 nowych testów PASS.

CI be31ba6: run 46293415246 failure wyłącznie gitleaks; pozostałe 3 jobs success.
Lokalny Gitleaks v8.24.3 na samej historii feat/r0-search: 47 commits, 0 findings.
Pełny zakres po git fetch: 70 commits, 3 findings w 5ff5a537 (tylko origin/feat/r0-qa24).
Nie zmieniono cudzej gałęzi ani reguł CI/Gitleaks. CI-001 wymaga koordynacji;
roadmap celowo Blocked zamiast Done do uzyskania zielonego pełnego CI.

## Odblokowanie 2026-11-29

[x] CI-001 rozwiązany: syntetyczne false positives QA24synth, cherry-pick 8ba0bad → 3d837fe. Pełny CI 46296494704 success (4 jobs). Status Done.
