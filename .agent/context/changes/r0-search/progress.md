# R0 search — postęp

Specyfikacja i plan: zaakceptowane przez koordynatora (polecenie właściciela).

- [x] Krok 0: cherry-pick 8ba0bad → 3d837fe, wyłącznie syntetyczna allowlista QA24synth.
- [x] Krok 1: REV-01 i REV-02, testy real Qdrant.
- [x] IDX-03: BM25 i kNN top50, ACL.
- [x] IDX-04: RRF k=60, wagi 1/1, top30.
- [x] IDX-07: debug trace.
- [x] API-11: JSON/SSE, 403/log, 406, QA-24, izolacja ACL.
- [ ] Implementation-review i pełne CI.

Graft check: Permission denied; użyto dokumentacji i focused rg. Bez płatnych wywołań.

Krok 1: 61 PASS (real Qdrant), mypy PASS. Krok 0 CI 46296494704 success.

IDX-03: 63 PASS real Qdrant, lint/mypy PASS. Krok 1 CI 46296718560 success.

IDX-04: oracle i top30 2 PASS; deliberate-break k=61: 2 FAIL; lint/mypy PASS.

IDX-07: obiekt śladu bm25/knn/rrf, rank/score/P(null), pozycje obu list w RRF, bez tekstu. 3 focused PASS, lint/mypy PASS; opt-in API w następnym etapie.

API-11: 90 PASS (w tym real Qdrant przez API i ingest adapter), ruff/mypy/build PASS. IDX-04 CI 46296966979 success; IDX-07 CI 46297056156 success. Niezależny implementation-review w toku; diagram po przypięciu kodu w commicie.
