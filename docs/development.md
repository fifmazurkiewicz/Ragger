# Local development

Requires Python 3.12, uv, Node 22.22.2+ (22.x) or 24.15.0+ (24.x); CI/Compose use Node 24, npm. Docker Compose v2 is optional for native development and required for the three-service stack.

On the owner's Mac Docker comes from **OrbStack**: add `~/.orbstack/bin` to `PATH`
(`export PATH="$HOME/.orbstack/bin:$PATH"`). Qdrant from this compose file already
runs locally on http://127.0.0.1:6333 (v1.16.3): `docker compose up -d qdrant`,
check with `curl -s http://127.0.0.1:6333/` or `docker compose ps`.

## Native

In `backend/`: `uv sync --frozen`, then `uv run uvicorn ragger.main:app --host 127.0.0.1 --port 8000 --reload`.
In `frontend/`: `npm ci`, then `npm run dev`. Open http://127.0.0.1:5173.
Vite proxies `/health` to port 8000; no browser CORS configuration needed.
`GET /health` → `200 {"status":"ok"}` is process liveness, not Qdrant/provider readiness.
No credentials, Qdrant or Docker are needed for this check. UI request times out after 5 seconds.

## Compose

`docker compose up --build` starts Qdrant, backend and the Vite development server.
When using the existing OrbStack project from a worktree, run
`docker compose -p ragger up --build -d` to reuse its Qdrant container and volume
instead of creating another project competing for port 6333.
SH-12 verified the full stack on 2026-11-29: backend and Vite `/health`, frontend `/`,
and Qdrant `/` and `/readyz` all returned HTTP 200; backend was healthy.
Ports 6333, 8000, 5173 bind only to loopback. Qdrant dashboard: http://127.0.0.1:6333/dashboard.
Qdrant v1.16.3 persists in the `qdrant_data` named volume; `docker compose down` preserves it.
Backend state (uploaded PDFs and SQLite, SH-11) lives in the `ragger_data` volume mounted at
`/data` inside the backend container: `pdfs/` for files, `sqlite/ragger.db` for metadata (ING-01).
`docker compose down` keeps both volumes; `docker volume rm …_ragger_data` wipes uploads and DB.
Native dev without Compose: set `RAGGER_DATA_DIR` to a writable directory (e.g. `RAGGER_DATA_DIR=.data`).
No local model service. No production packaging or deployment is configured.

## Bench (golden set)

In `bench/`: `uv sync --locked` (add `--extra extract` for Docling), then the
`ragger-bench` CLI: `import ../dane/PKOBP/manifest.yaml --bank-id pko`, `extract`,
`generate --dry-run` (cost estimate; a real `generate` calls OpenRouter and is paid — load the key with
`uv run --env-file ../.env ...` and keep `--max-cost-usd` below the owner's budget),
`review` (http://127.0.0.1:8767), `promote`, `validate`. Details: `bench/README.md`.
The corpus lives in `dane/<Bank>/` outside git; `bench/corpus/manifest.yaml` (tracked)
records URL and sha256 of every PDF. Golden v1 covers PKO BP only (D-98).

## Configuration

`.env.example` documents names only. Optional: create a local `.env` yourself for Compose; never commit it.
Native backend reads exported environment variables (not implicit dotenv files).
`OPENROUTER_API_KEY`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL`, `SENTRY_DSN`, `QDRANT_URL`, `RAGGER_DATA_DIR` are backend-only.
`BACKEND_URL` configures the Vite server proxy, default http://127.0.0.1:8000.
Compose overrides QDRANT_URL/BACKEND_URL with service DNS names. No VITE credential variables.
Provider integrations are not initialized by the skeleton. Sentry ingestion/privacy verification remains OPS-01, Langfuse QA-01; configured values alone do not activate telemetry.

## Ingest (backend)

In `backend/`: `uv sync --frozen --group ingest` installs shared `packages/ragger-docling`
(Docling 2.154.0, same as `ragger-bench extract`). Module `ragger.ingest.ingest_pdf` converts a
local PDF path to full Markdown, per-page Markdown and table Markdown (no OCR, D-24).
Integration tests on the PKO corpus need `dane/PKOBP/` next to the repo root: `uv run --group ingest pytest tests/test_ingest_docling.py`.
CI job `backend-ingest` installs the `ingest` group and runs `tests/test_ingest_docling_ci.py` on a checked-in PDF fixture (default `uv sync` in job `backend` does not install Docling).

## Checks

Backend: `uv run pytest`; `uv run ruff check .`; `uv run ruff format --check .`; `uv run mypy src`; `uv build`.
Ingest tests locally: `uv sync --frozen --group ingest` then `uv run --group ingest pytest tests/test_ingest_docling_ci.py tests/test_ragger_docling_options.py`.
Bench: `uv run pytest`; `uv run ruff check .`; `uv run ruff format --check .`; `uv run mypy`.
Frontend: `npm run lint`; `npm run format:check`; `npm run typecheck`; `npm test`; `npm run build`.
Compose: `docker compose config --no-env-resolution` (or plain `docker compose config` with no credentials set; plain output may include local secrets).
CI uses frozen uv/npm locks, Python 3.12 and Node 24. Gitleaks scans history without a paid action license. Workflow runs on pushes to main, PRs and manual dispatch (jobs: gitleaks, backend, frontend, bench; actions pinned to commit SHAs). Known blocker: GitHub has created no Actions runs for this repo so far — the owner checks billing / Actions lock (SH-06).

## Klucze API (AUTH-06)

Ustaw lokalnie `RAGGER_API_KEY_PEPPER` (≥32 znaki, np. `openssl rand -hex 32`; nie commituj).
`cd backend && uv run ragger-admin group create support` →
`uv run ragger-admin key create --app simplybot --group support --scope read` (klucz pokazany raz) →
`key list | rotate KEY_ID | revoke KEY_ID`. Dostęp do tras przez `X-API-Key` włącza API-04.

Rotacja: `key rotate KEY_ID [--grace SEKUNDY]` wystawia nowy klucz, a stary działa jeszcze przez okno przejściowe
(domyślnie `RAGGER_API_KEY_ROTATION_GRACE_SECONDS=300`; `--grace 0` = odwołanie od razu); `key revoke` kończy okno natychmiast.
Limity są w pamięci procesu (jeden worker w R3): `rate_limit_per_minute` per klucz oraz 10 nieudanych uwierzytelnień
na minutę per adres klienta (potem 429 bez sprawdzania klucza). Restart zeruje liczniki, a przy wielu workerach limit się
mnoży — znane ograniczenie do czasu wspólnego magazynu (np. Redis) przy skalowaniu. Za proxy adres klienta musi pochodzić
z zaufanego nagłówka (uvicorn `--proxy-headers`), inaczej wszyscy klienci dzielą jeden licznik.
