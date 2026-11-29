# Postęp — QA-22 (część 1)

| Etap | Status |
|---|---|
| Plan | Done — zaakceptowane przez koordynatora |
| Implementacja runner + ingest + metrics + fake API | Done |
| Testy (sieć zablokowana) | Done — 236 passed, 1 skipped |
| implementation-review | Done — PASS (sesja, niezależny niedostępny) |
| Roadmap + CI | In progress |
| **Część 2** (żywy stos) | Done — `20261129T220344Z` w `bench/reports/` |

## Część 2 (2026-11-29)

- Branch: `feat/qa-22-part2` @ `cccb4bc` (bez merge).
- Stos: Qdrant compose `ragger-qa22`, backend `uvicorn` + OpenRouter z `.env`.
- Ingest: 10 PDF-ów wymaganych przez golden-v1 (40 case'ów).
- RRF: hit@1 **50%**, hit@5 **75%**, hit@10 **82.5%**.
- Runner: bez `include_stages`; bez `scope.group_ids` (R0 `local`); ingest tylko doc'y z golden.
- Luki R0: groups w golden vs ACL; lista chunków z Qdrant; draft 40 case'ów (D-119).

## Dowóz tor Claude (2026-11-29, PR feat/live-bench-contract)

- `ragger-bench run --api-key-env ZMIENNA` → `X-API-Key` (zgodnie z kontraktem i #12; nie Bearer); w raporcie tylko nazwa zmiennej.
- Kontrakt `docs/api/admin.openapi.yaml` (propozycja: grupy, klucze, aplikacje, rotacja, revoke, `PUT …/groups`) + `backend/tests/test_auth_contract.py` (10 testów na OpenAPI, bez zależności od #12). `Retry-After` w 429 search.
- Zostaje: test runtime kontrakt↔trasy admina (po implementacji przez codex), `security` w search po zamontowaniu `require_api_key`.
