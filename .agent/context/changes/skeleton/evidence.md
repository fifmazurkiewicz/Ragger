# Verification evidence

## TDD
Before implementation: pytest 2 collection errors (missing main/config); Vitest import error (missing App).
After implementation: pytest 3 pass, Vitest 6 pass.
Deliberate regression: health returns invalid status; test_health fails (exit 1); file restored in finally.

## Regression table
| Test | Expected behavior | Regression detected / breaking change |
|---|---|---|
| health | 200 with exactly status=ok, no synthetic credential | missing route/status, exposing settings |
| blank configuration | optional credentials may be empty; SecretStr masks repr | requiring keys or plain secret repr |
| qdrant override | environment selects Compose service URL | hard-coded localhost |
| pending UI | loading remains visible before response | premature success |
| healthy UI | actual JSON status=ok reports success | wrong contract handling |
| unavailable UI (4 cases) | network, HTTP 503, wrong status, invalid JSON show unavailable | false success or unhandled rejection |

## Commands
- uv run pytest: 3 passed.
- uv run ruff check .: pass (initial long test line fixed by formatter).
- uv run ruff format --check .: 5 formatted files, pass.
- uv run mypy src: pass, 3 source files.
- uv build: wheel and sdist pass.
- frontend lint, prettier check, tsc: pass.
- npm test: 6 pass; npm run build: pass.
- Native smoke: started uvicorn and Vite on loopback; GET Vite /health returned FastAPI 200 {status:ok}; processes stopped.
- docker compose config: command not found (exit 127). Docker absent from PATH and standard installation paths. Image build/runtime and Compose schema validation remain unverified.
- Gitleaks: no local binary or Docker; CI command reviewed, not run locally.
- Graft check: sandbox npm DNS denied, escalated retry Permission denied; used focused rg/documentation.

## CI diagnosis (read-only, 2026-11-29)
`gh api repos/fifmazurkiewicz/Ragger/actions/permissions`: enabled=true, allowed_actions=all, sha_pinning_required=false.
Workflow API: one active CI workflow on main; created 2026-11-28. Repo private, not archived/disabled; default main.
`actions/runs`: total_count=0; gh run list empty. Workflow already had push main and pull_request; commits contain no skip annotations.
Default token read-only is sufficient for these checks. No evidence of repo-level disabled Actions.
Billing API unavailable (404 / missing user scope); no permission refresh or settings changes attempted.
Root cause cannot be established from accessible API. Possible account billing/policy or suppressed push events need owner-side inspection. Do not claim private status or the Gitleaks license explains zero workflow runs. GitHub documents GITHUB_TOKEN event suppression, but no evidence those credentials pushed these commits: https://docs.github.com/en/actions/concepts/security/github_token
Existing gitleaks-action replaced with pinned CLI image to avoid action-license dependency; this does not prove/repair the missing-trigger cause.
No push, dispatch, repo-settings write or external message performed.

## Scope and handoff
Only new docs/development.md changed under docs; bench untouched. Existing architecture files untouched (SH-04/diagram owner). No new runtime architecture beyond agreed Compose services.
SH-05/08 implemented; SH-06 configured but hosted execution unverified; SH-07 authored but Docker validation blocked. Owner integrates these statuses into roadmap. SH-10 owner should integrate local draft risk map. OPS-01 remains production-readiness gap: no Sentry ingestion initialized by this skeleton.

Final review fix: Node engines ^22.22.2 || ^24.15.0 matches installed jsdom; npm ci and all frontend checks pass on local Node 22.23.2. CI/Compose select Node24. Compatible union avoids rejecting the verified local runtime. Reviewer recheck requested.

Independent reviewer final outcome APPROVE; REV-001 verified in package/lock/docs.
