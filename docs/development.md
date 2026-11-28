# Local development

Requires Python 3.12, uv, Node 22.22.2+ (22.x) or 24.15.0+ (24.x); CI/Compose use Node 24, npm. Docker Compose v2 is optional for native development and required for the three-service stack.

## Native

In `backend/`: `uv sync --frozen`, then `uv run uvicorn ragger.main:app --host 127.0.0.1 --port 8000 --reload`.
In `frontend/`: `npm ci`, then `npm run dev`. Open http://127.0.0.1:5173.
Vite proxies `/health` to port 8000; no browser CORS configuration needed.
`GET /health` → `200 {"status":"ok"}` is process liveness, not Qdrant/provider readiness.
No credentials, Qdrant or Docker are needed for this check. UI request times out after 5 seconds.

## Compose

`docker compose up --build` starts Qdrant, backend and the Vite development server.
Ports 6333, 8000, 5173 bind only to loopback. Qdrant dashboard: http://127.0.0.1:6333/dashboard.
Qdrant v1.16.3 persists in the `qdrant_data` named volume; `docker compose down` preserves it.
No local model service. No production packaging or deployment is configured.

## Configuration

`.env.example` documents names only. Optional: create a local `.env` yourself for Compose; never commit it.
Native backend reads exported environment variables (not implicit dotenv files).
`OPENROUTER_API_KEY`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL`, `SENTRY_DSN`, `QDRANT_URL` are backend-only.
`BACKEND_URL` configures the Vite server proxy, default http://127.0.0.1:8000.
Compose overrides QDRANT_URL/BACKEND_URL with service DNS names. No VITE credential variables.
Provider integrations are not initialized by the skeleton. Sentry ingestion/privacy verification remains OPS-01, Langfuse QA-01; configured values alone do not activate telemetry.

## Checks

Backend: `uv run pytest`; `uv run ruff check .`; `uv run ruff format --check .`; `uv run mypy src`; `uv build`.
Frontend: `npm run lint`; `npm run format:check`; `npm run typecheck`; `npm test`; `npm run build`.
Compose: `docker compose config --no-env-resolution` (or plain `docker compose config` with no credentials set; plain output may include local secrets).
CI uses frozen uv/npm locks, Python 3.12 and Node 24. Gitleaks scans history without a paid action license. Workflow runs on pushes to main, PRs and manual dispatch.
