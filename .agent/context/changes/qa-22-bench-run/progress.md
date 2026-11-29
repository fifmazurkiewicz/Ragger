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