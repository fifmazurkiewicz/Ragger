# API-02 evidence / regression table

Source: approved owner SSE stub request, docs/testing-strategy.md, D-115.

| Test | Expected observable behavior | Regression caught |
|---|---|---|
| stream with/without fragment | fragments → explicit stub abstention → done, matching trace | changed order, lost fragment, fake grounded answer |
| scope and invalid body | 403 foreign group, safe 400 invalid body | scope bypass / reflected secret input |
| bearer | 401 without key | unauthorized retrieval |
| retrieval failure | safe 503 before SSE starts | success stream on provider failure |
| OpenAPI | SSE content + Bearer contract | unregistered or JSON-only endpoint |

Red: all 7 initial cases failed 404 before implementation.
Green: full backend with loopback Qdrant 235 passed, 4 optional ingest skipped.
Focused final fixture check: 8 passed. Ruff lint, mypy src, uv build pass.
Deliberate break: answer abstain changed to false; both stream cases failed;
source restored. No paid calls, benchmark, dependencies or roadmap modifications.

Scope is an adapter over existing ACL-scoped search; no new provider or generated
answer. Retrieval completes before SSE begins; errors remain JSON HTTP responses.
Runtime OpenAPI plus development docs describe placeholder event payloads.
