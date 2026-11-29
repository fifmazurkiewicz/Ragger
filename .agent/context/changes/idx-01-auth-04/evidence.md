# Dowody IDX-01 / AUTH-04

## Wykonanie 2026-11-29
- Plan/spec: zaakceptowane przez koordynatora (zlecenie i wznowienie).
- Graft check exit 126: Permission denied. Focused rg jako fallback.
- Docker: izolowany `ragger-idx01-test`, serwer qdrant/qdrant:v1.16.3,
  tylko 127.0.0.1:16333; bez danych użytkownika i bez płatnych API.
- RED: pytest tests/test_qdrant.py -> ModuleNotFoundError ragger.qdrant.
- GREEN: QDRANT_TEST_URL=http://127.0.0.1:16333 uv run pytest -q -> 38 passed.
- Deliberate break: query_filter zastąpiony pustym Filter; 2 failed (dense/sparse
  ujawniły obcy punkt), 14 passed; przywrócono plik, pełny GREEN 38 passed.
- ruff check backend: PASS; ruff format --check backend: 13 unchanged PASS.
- mypy backend/src: PASS (8 plików); uv build: sdist i wheel PASS.
- Niezależny reviewer powtórzył 16 testów test_qdrant.py: PASS; ruff/mypy PASS.
- Lokalny sandbox blokował połączenie sieciowe; real testy uruchomiono z dostępem
  do localhost po akceptacji narzędzia. Nie zastąpiono ich local/in-memory Qdrant.

## Regresje (behaviors ze zlecenia, SH-13, D-02/D-116)

| Test | Zachowanie / regresja wykrywana | Zmiana łamiąca |
|---|---|---|
| missing_principal_is_denied | brak tożsamości nie daje filtra publicznego | zwrócenie pustego filtra |
| invalid_vectors_rejected (4) | błędny wymiar/NaN/duplicate/negative sparse blokowane | usunięcie walidacji |
| acl_real_qdrant (dense/sparse) | owner OR group, scope tylko AND, brak ACL niepubliczny, obcy owner/group/doc zero | pominięcie filtra, OR scope, usunięcie required ACL |
| provision_and_upsert_visibility | oba wektory, indeksy payload, idempotentny provisioning/upsert i aktualizacja UUID, błąd typu bez utraty punktów | recreate zamiast verify, losowe ID, brak indeksów |
| index_errors_and_missing_visibility_are_not_success | readiness/provider/upsert/readback error nie daje sukcesu ani prywatnego exception string | pominięcie guard/readback lub propagowanie surowego błędu |
| invalid_batch_leaves_existing_points_unchanged (3) | brak/extra ID i mutacja wektora odrzucone przed zapisem | walidacja dopiero w pętli zapisów |
| incompatible_collection_is_never_recreated (5) | wymiar/distance/sparse/extra vector/multivector fail bez kasowania | akceptacja mismatch lub recreate |
| startup_without_qdrant_preserves_liveness_and_denies_index | liveness bez usługi, indeks zamknięty | startup crash lub odczyt mimo not-ready |
| startup_provisions_and_reuses_contract_collection | dwa rzeczywiste startupy provisionują zgodnie z kontraktem | brak lifespan/provisioning |

## Ograniczenia zakresu
- Nie ma jeszcze endpointów search/ingest; kolejne integracje muszą korzystać
  z QdrantIndex.query i serwerowego Principal (403/log na poziomie API-11).
- Embeddingi/BM25 i ich wspólny słownik dopiero IDX-02/ING-04.
- Brak automatycznej migracji schematu, retry, atomowej wymiany dokumentu.
- Lokalny kontrakt R0 bez telemetrii zachowany; Sentry nieaktywny (OPS-01).

## REV-001
Multivector test RED: 1 failed / 16 passed. Po guardzie pełna suite 39 passed;
niezależny reviewer ponowił 39 passed i wydał approve. Ruff/mypy/build PASS.
Test liveness izolowany od użytkowego Qdrant; łączy się z portem 1.

## Diagram
Archify architecture: docs/architecture/idx-01-auth-04.architecture.json + HTML.
Pinned source commit a6cbd55. Finalize: validate/deliver/check/browser-check PASS,
9/9 showcase, 0 warnings/errors; visual_review not_requested (bez oceny obrazów).
Chrome wymagał dostępu poza sandboxem; ponowienie tych samych bajtów PASS.
Spec SHA256 4080a3694020833bf9e196f26c9418700ffe139f4c91913a80485779f70c2e23.
HTML SHA256 8a1e24a2992cb8ed3cea76fc6a9e33b135a68cd65ed2317b52d256d9c82f2f50.

Board self_check: plan-kanban.html i review-decisions-kanban.html PASS.

## CI / push
Push tylko origin/feat/r0-search, bez merge i force.
Workflow dispatch dla a6cbd55: https://github.com/fifmazurkiewicz/Ragger/actions/runs/46291412715
`gh run watch 46291412715 --exit-status`: success. Obejmuje backend real Qdrant,
ruff/format/mypy/tests/build oraz pozostałe joby workflow (frontend/bench/gitleaks).
Końcowy commit dokumentacji otrzyma ponowny dispatch; wynik w handoff rozmowy.
