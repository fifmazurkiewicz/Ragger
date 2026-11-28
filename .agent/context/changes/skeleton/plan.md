# Skeleton implementation plan
Goal: SH-05–08, isolated branch feat/skeleton; no push, merge, repo settings changes, bench edits or existing docs edits.
Spec: owner request; docs/vision.md D-27/D-16/D-44/D-53; docs/roadmap.md.
Architecture: browser → Vite /health proxy → FastAPI liveness. Qdrant independent persistent service. No models or outbound telemetry in this foundation; OPS-01 owns ingestion privacy verification.
Assumptions: GET /health returns 200 {"status":"ok"}, liveness only; ports 5173/8000/6333 on loopback; Vite dev server in local Compose; npm lock + uv lock.
Alternative: production reverse proxy adds unnecessary packaging for local development; choose Vite proxy without CORS.

## Steps
- [x] Write backend contract/settings tests and frontend success/error/pending tests; observe red before implementation.
- [x] Implement Python 3.12 src package, settings, health; React/TS/Tailwind page; lock dependencies.
- [x] Add env template, Dockerfiles/Compose, CI and development instructions.
- [x] Run pytest, ruff check/format, mypy, frontend lint/format/type/test/build, compose config; record unavailable tools.
- [x] Independent implementation review, fix findings, commit branch only.

## Draft risk map (owner ratings unconfirmed; no reduction of depth)
Project testing-strategy.md absent at branch base; isolation forbids creating it. Change-local map for SH-10 owner to integrate.
| Scenario | Impact | Likelihood | Check | Source |
|---|---|---|---|---|
| Local service cannot report alive without provider credentials | medium | medium | API integration, blank settings | SH-05/08 |
| UI falsely reports ready on outage, malformed response or pending request | medium | medium | DOM tests, actual fetch boundary | SH-05 |
| Health leaks configured credentials | high | low | API test with synthetic key | AGENTS privacy/SH-08 |
| Local services exposed on LAN or data lost on restart | high | low | compose config, static port/volume review; runtime gap without Docker | D-16/17/53 |
| CI misses failures | medium | medium | same commands locally + workflow review | SH-06 |

Review focus: absent credentials, malformed health, network rejection, non-200 response, localhost binding. No auth/data ingestion added.

Verification limits: Docker/Compose and local Gitleaks unavailable; hosted CI cannot run without authorized push. These are disclosed, not passing checks.
