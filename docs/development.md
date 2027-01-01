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
No credentials, Qdrant or Docker are needed for this check. Startup attempts
idempotent Qdrant provisioning; if unavailable or incompatible, liveness still
works and `app.state.index_ready` is false. The index adapter refuses reads/writes
until successfully provisioned. Restart after restoring Qdrant; no silent retries.
UI request times out after 5 seconds.

## Compose

`docker compose up --build` starts Qdrant, backend and the Vite development server.
When using the existing OrbStack project from a worktree, run
`docker compose -p ragger up --build -d` to reuse its Qdrant container and volume
instead of creating another project competing for port 6333.
SH-12 verified the full stack on 2026-11-29: backend and Vite `/health`, frontend `/`,
and Qdrant `/` and `/readyz` all returned HTTP 200; backend was healthy.
Ports 6333, 8000, 5173 bind only to loopback. `docker-compose.yml` maps the UI to 5173. `ragger-bench` lab treats 8000/5175/6333 as the owner's shared stack (project `ragger-local`, UI on 5175) and refuses to touch those ports (`bench/src/ragger_bench/lab_stack.py`). Qdrant dashboard: http://127.0.0.1:6333/dashboard.
Qdrant v1.16.3 persists in the `qdrant_data` named volume; `docker compose down` preserves it.
Backend state (uploaded PDFs and SQLite, SH-11) lives in the `ragger_data` volume mounted at
`/data` inside the backend container: `pdfs/` for files, `sqlite/ragger.db` for metadata and
`sqlite/bm25.sqlite3` for the BM25 dictionary (ING-01, shared with search).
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

## Dokumentacja (MkDocs)

Strona z `docs/` (MkDocs + Material, mkdocstrings dla pakietu `ragger`); zależności są w grupie `dev` backendu.
Z roota repozytorium:

```bash
uv run --project backend mkdocs serve -a 127.0.0.1:8091
uv run --project backend mkdocs build --strict   # poza CI (D-149); wynik w site/ (git-ignored)
```

Diagramy HTML z `docs/architecture/` są kopiowane do `site/` jako pliki statyczne i podlinkowane w nawigacji.
Statyczne strony nie mają nawigacji MkDocs, więc każdy `docs/**/*.html` ma link „← Dokumentacja”.
Po dodaniu lub przegenerowaniu strony (np. `archify finalize`, który go usuwa) uruchom
`python3 scripts/docs_home_link.py`; sprawdź lokalnie przez `--check` (CI tego nie robi, D-149). Generator Kanbana dodaje link sam.
`docs/coordination-handoff.md` (lokalny) jest wykluczony ze strony (`exclude_docs`).

## Configuration

`.env.example` documents names only; `.env.required` lists the minimal local set
(`RAGGER_API_KEY_PEPPER`, `RAGGER_API_KEY`, `OPENROUTER_API_KEY`, `ADMIN_*`).
Optional: create a local `.env` yourself for Compose; never commit it.
Native backend reads exported environment variables (not implicit dotenv files). To load the root file, start it with `uv run --env-file ../.env uvicorn ragger.main:app --host 127.0.0.1 --port 8000` in `backend/`. Keep unused variables commented out: an empty `QDRANT_COLLECTION=` fails validation.
`OPENROUTER_API_KEY`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL`, `SENTRY_DSN`, `QDRANT_URL`, `RAGGER_DATA_DIR`, optional `BM25_DICTIONARY_PATH`, optional `RAGGER_MANIFEST_PATH` are backend-only.
`BACKEND_URL` configures the Vite server proxy, default http://127.0.0.1:8000.
Compose overrides QDRANT_URL/BACKEND_URL with service DNS names. No VITE credential variables.

### Stabilny lokalny `RAGGER_API_KEY`

Ustaw raz w `.env` klucz w formacie `rgr_<16hex>.<secret>` oraz `RAGGER_API_KEY_PEPPER` (≥32 znaki).
Przy starcie backendu (gdy pieprz jest ustawiony) ten sam klucz jest upsertowany dla aplikacji
`local` (grupa `local`, scope `read`+`write`) — **bez rotacji** przy każdym restarcie.
Drugi start z tym samym `.env` to no-op.
Opcjonalne `RAGGER_API_KEY_GROUPS=simplybot` (slugi po przecinku) dopisuje kluczowi dodatkowe grupy przy starcie
(addytywnie, bez rotacji i bez usuwania członkostw) — tak klucz z `.env` obsłuży `scope.group_ids=["simplybot"]`.
Opcjonalne `RAGGER_API_KEY_SCOPES=read,write,groups` (lista po przecinku; dozwolone `read`, `write`, `groups`, `logs`, `analyze_reindex` (tryb „Analizuj i reindeksuj”, D-148, [kontrakt](api/analyze-reindex.openapi.yaml)); logi: [`ops/log-console.md`](ops/log-console.md)) ustawia scope klucza
przy każdym starcie, także na istniejącym kluczu i bez rotacji (zawężenie, np. `read`, też działa). Puste = `read,write` (bez zmiany zachowania;
istniejące scope nietknięte). Nieznany scope przerywa start czytelnym błędem. `groups` jest potrzebny do `/v1/groups` (D-135), np. dla SimplyBot.
Compose przekazuje `RAGGER_API_KEY_PEPPER`, `RAGGER_API_KEY`, `RAGGER_API_KEY_GROUPS` i `RAGGER_API_KEY_SCOPES` do backendu. Dokumenty ACL: `ragger-admin corpus grant --group local`.
CLI `ragger-admin seed simplybot` nadal działa, ale happy path lokalny = tylko env.
Optional `ANSWER_MIN_RERANK_SCORE` (API-08, 0..1): when set and the best Cohere score of all returned fragments is below it, `/v1/answer` replies "Nie wiem." without calling the answer LLM (fragments are still shown). Unset = off; it never applies when rerank was skipped (RRF scores are not comparable). With the same threshold, an answer whose every cited fragment scores below it is replaced with "Nie wiem." (F4; the pre-LLM gate checks only the best fragment). The value must be calibrated on the golden `must_abstain` cases by the owner's benchmark run; leave it unset until then.
The decision stage (IDX-05, filter after RRF, before Cohere) uses the same `OPENROUTER_API_KEY` and is always Gemini Decisions (`google/gemini-decision-1`, D-140); `pipeline.decider="none"` disables it. The query router (RT-01) and the agent judges (AG-02/AG-03) use the same model. Threshold P(yes) = 0.75 and models are code constants, not env variables. Without the key or on a provider error search degrades to RRF order and reports `gemini_decisions_skipped`; no automatic retries of paid calls (except the single 429 retry, D-128). `timings_ms.gemini_decisions` carries the decision-stage time. `timings_ms` adds up to `total`: `rewrite` + `bm25_knn` + `rrf` + `gemini_decisions` + `rerank` + `agent` + `other` (rest: serialisation, fragment building). Stage values are summed over all passes (weak-result fallback, agent loop), so a second pass is not hidden; with `debug=true` `bm25`, `embedding` and `knn` break down the parallel `bm25_knn` block and are not added to the sum. `rewrite_ttft` (D-151) is a sub-metric of `rewrite`: ms from sending the rewrite call to the model to its first content token. It is not added to the sum (`other` ignores it). The call is streamed only for this measurement (same prompt, schema, limits; the timeout still bounds the whole call); the key is absent when no LLM rewrite ran (always on `/v1/simplybot/search`, D-145) or the provider answered without streaming. Query classification uses Gemini Decisions, which does not stream, so it has no first-token value. The same map is exported as `stages_ms` in the Langfuse `search_outcome` metadata.
Embedding HTTP client is initialized at startup with keepalive limits; lifespan warm-up loads spaCy/BM25, pings Qdrant, opens OpenRouter, and issues one tiny query embed (`warmup`) so the first user search is not a cold start. Further paid embedding/decision/rerank/LLM calls happen only on real indexing/search/answer. Sentry ingestion/privacy verification remains OPS-01, Langfuse QA-01 / QA-15 (`docs/ops/langfuse-dashboard-qa15.md`); configured values alone do not activate telemetry.

## Ingest (backend)

In `backend/`: `uv sync --frozen --group ingest` installs shared `packages/ragger-docling`
(Docling 2.154.0, same as `ragger-bench extract`). Module `ragger.ingest.ingest_pdf` converts a
local PDF path to full Markdown, per-page Markdown and table Markdown (no OCR, D-24).
Integration tests on the PKO corpus need `dane/PKOBP/` next to the repo root: `uv run --group ingest pytest tests/test_ingest_docling.py`.
CI does not run the Docling tests (D-149; default `uv sync` in job `backend` does not install Docling). After ingest changes run `tests/test_ingest_docling_ci.py` (checked-in PDF fixture) locally.

## Kontrakt `/v1` i błędy (stan 2026-12-20)

- **Zamrożony kontrakt:** `docs/api/search.openapi.yaml` + migawka `docs/api/v1-baseline.json`; każda zmiana migawki wymaga
  wpisu w `docs/api/CHANGELOG.md` (znacznik `baseline: <12 znaków sha256>`) i podbicia `info.version`
  (`tests/test_v1_compat.py`, `tests/test_contract_governance.py`). Odświeżenie migawki po zgodnej zmianie:
  `RAGGER_UPDATE_V1_BASELINE=1 uv run pytest tests/test_v1_compat.py`, potem wpis w CHANGELOG. Zasady: `docs/api/versioning.md`.
  Konsument SimplyBot: `docs/api/consumers/simplybot.json`.
- **Błędy:** zamknięty katalog kodów, `trace_id`, `Retry-After` — `docs/api/errors.md`, test `tests/test_error_contract.py`.
- **Cytaty:** stałe pola źródła (`content_hash` jako wersja fragmentu, strony, sekcja; `source.label` tylko do wyświetlania).
- **Pierwsza aplikacja w 10 minut:** `docs/client-onboarding.md`.

## Klucze, limity, izolacja

Każda aplikacja ma własne klucze (ważność, rotacja z oknem przejściowym, audyt zmian), zakresy `read`/`write` i grupy.
`POST /v1/records` zapisuje rekordy pod kluczem (izolacja per klucz, `external_id` w obrębie klucza). Dzienny budżet kosztu
LLM per klucz: `RAGGER_DAILY_COST_BUDGET_USD` (USD, UTC; `0` = bez limitu); po przekroczeniu odpowiedź 429 `budget_exceeded`.
Limity i błędy 429: `docs/api/errors.md`, test `tests/test_rate_limits_quotas.py`. Izolacja klientów: `tests/test_client_identity.py`, `tests/test_auth07_acl_isolation.py`.

## Laboratorium eksperymentów

Specyfikacja: `docs/eval/experiments-lab.md`. Runner: `ragger-bench lab` (rozmiar fragmentów × `top_k`, `--dry-run` pokazuje koszt;
płatny przebieg tylko z `--approve-cost-usd` i własną instancją Qdrant) zapisuje plik `experiment-run.v1`. Ekran **Laboratorium · chunk × top_k**
(`frontend/src/features/lab`) czyta ten plik i wykresy; nie startuje płatnych przebiegów.

## Monitoring i bezpieczeństwo (OPS-01 / GR-01)

- **Sentry jest opt-in:** pusty `SENTRY_DSN` = wyłączony; DSN ustawia właściciel lokalnie. Wysyłamy tylko metadane techniczne
  (allowlista, bez treści zapytań/dokumentów). Szczegóły i test wychodzącego zdarzenia: `docs/monitoring.md`.
- **XSS/CSP:** dev i preview Vite wysyłają CSP, `nosniff` i `no-referrer` (`frontend/vite/csp.ts`); treść PDF zawsze jako tekst
  (`PlainText`), testy wrogiego HTML w `PlainText.xss.test.tsx`.
- **MCP:** serwer `search`/`answer` jest szkicem (PR #265), niescalony.

## Checks

Backend (CI: job `backend`): `uv run pytest`; `uv run ruff check .`; `uv run ruff format --check .`; `uv run mypy src`; `uv build`.
Ingest tests locally: `uv sync --frozen --group ingest` then `uv run --group ingest pytest tests/test_ingest_docling_ci.py tests/test_ragger_docling_options.py`.
Bench: `uv run pytest`; `uv run ruff check .`; `uv run ruff format --check .`; `uv run mypy`.
Frontend: `npm run lint`; `npm run format:check`; `npm run typecheck`; `npm test`; `npm run build`.
Compose: `docker compose config --no-env-resolution` (or plain `docker compose config` with no credentials set; plain output may include local secrets).
CI (D-149) runs the `gitleaks` history scan (`secrets.yml`, on every push to main and PR) and, in `ci.yml`, the `backend` (ruff, mypy, pytest with a real Qdrant, `uv build`) and `frontend` (lint, format, typecheck, tests, build) jobs, with frozen uv/npm locks, Python 3.12, Node 24 and actions pinned to commit SHAs. `ci.yml` runs on pushes to main, PRs and manual dispatch; a new push cancels the previous run of the same branch/PR. Changes only under `docs/**`, `benchmarks/**` or root `*.md` are skipped, although some backend contract tests read `docs/api/`: after such a change run `uv run pytest` locally or dispatch the workflow. Bench checks and the docs build are not in CI. Before every commit run `scripts/check-secrets.sh` on the staged changes (`AGENTS.md`).

## Qdrant adapter (IDX-01 / AUTH-04)

`qdrant-client==1.16.2` is pinned for server v1.16.3 (same minor). FastAPI lifespan
creates/verifies `ragger_chunks_v1` from `contracts/qdrant.json`, adds missing
payload indexes, refuses incompatible vectors/index types or extra indexes, and
never deletes/recreates existing data. Client closes on shutdown. Startup failure
logs only `index_unavailable`, without SDK exception strings or payloads.

`ragger.indexing.TextChunkIndexer` implements the unchanged
`ChunkIndexer.index_chunks(chunks)` Protocol. FastAPI exposes it at
`app.state.index`; ingest supplies Chunk text and metadata, never vectors.
It composes `PolishBM25` and `OpenRouterEmbeddings` with the existing Qdrant
upsert/ACL boundary. The base `QdrantIndex.vector_provider` remains an injection
seam for tests and existing callers.
Empty batches do nothing; duplicate IDs and invalid vectors fail before writing.
Upsert uses chunk_id, `wait=True`, then retrieves all IDs/payloads/both vectors to
confirm visibility. Failures return `IndexingError`; partial writes may survive,
and retrying the same IDs overwrites them. This is not atomic document replacement.

All application retrieval uses `QdrantIndex.query(principal=..., vector=...,
using="dense"|"sparse", scope=...)`. `Principal` comes from trusted server context
(R0: `owner_id="local", group_ids=()`), never from request identity fields.
`acl_filter` combines owner OR groups, requires both ACL fields and ANDs scope.
`Scope` can narrow doc IDs, groups, owner; empty lists match nothing. Missing
principal raises `PermissionError` before any network request. No arbitrary
caller-supplied Qdrant filter or unfiltered application retrieve is exposed.
The internal retrieve after upsert is write acknowledgement, not a read endpoint.
API-level foreign-group 403/security log remains API-11 (no routes in this task).

Tests use real Qdrant, never the client's local/in-memory mode:

```sh
docker run -d --name ragger-idx01-test -p 127.0.0.1:16333:6333 qdrant/qdrant:v1.16.3
cd backend
QDRANT_TEST_URL=http://127.0.0.1:16333 uv run pytest
```

Use an isolated test server: tests create/delete only random `test_*` collections;
startup smoke additionally provisions the fixed contract collection without deletion.
Without `QDRANT_TEST_URL` integration tests skip locally; in CI missing URL fails.
CI supplies Qdrant v1.16.3 as a service container, waits for `/readyz`, and runs all
tests, including marker `integration`. No credentials or paid API calls are used.

Diagram adaptera: [edytowalne źródło](architecture/idx-01-auth-04.architecture.json), [HTML](architecture/idx-01-auth-04.html) — automatyczne kontrole i browser-check Archify PASS.

## Text vectors (IDX-02 / ING-04)

`OpenRouterEmbeddings(httpx.AsyncClient, api_key)` uses `baai/bge-m3`, 1024
finite nonzero dimensions, batches of 32 texts and a 30s per-request timeout.
No automatic retries or redirects. `embed_documents(texts)` preserves input
order even if the provider reorders results. `embed_query(text)` has a bounded
256-entry in-memory LRU per client; it returns copies and never caches failures.
Cache lifetime is the process lifetime; text keys are private and never logged.
`app.state.embeddings` is the shared query client (search routes remain IDX-03/API-11).
Missing key, malformed output, provider denial and timeout produce only
`IndexingError("embedding_unavailable")`. HTTP clients close at shutdown.

`PolishBM25.document(text)` and `.query(text)` share lowercased spaCy PL lemmas,
skip punctuation/space, retain stopwords and numbers, and use identical weights:
`tf*(k1+1)/(tf+k1*(1-b+b*dl/avgdl))`, k1=1.2, b=.75, avgdl=256 lemmas.
This fixed reference length avoids changing old document weights as new chunks
arrive; tuning it requires reindexing. Qdrant applies IDF exactly once.
Query OOV terms are ignored, without adding dictionary entries. Empty sparse
vectors are valid (e.g. punctuation only).

spaCy 3.8 and `pl_core_news_sm==3.8.0` are locked runtime dependencies;
`uv sync --frozen` installs the model, including in Docker. No runtime downloads.
Model loads locally on first encoding; absent/wrong model fails indexing safely.
`app.state.bm25` is the shared query encoder. Missing model does not break liveness.

`BM25_DICTIONARY_PATH` defaults to `.data/bm25.sqlite3` relative to backend cwd.
SQLite stores only lemma→uint32 IDs and tokenizer/model/BM25 metadata, no chunk
text. Append-only IDs are allocated transactionally and survive restarts; metadata
mismatches are rejected. Keep the dictionary together with its Qdrant collection:
back up and restore both, use a distinct pair per corpus, and never delete/replace
the dictionary while keeping old Qdrant points. A missing dictionary creates a
new vocabulary and is safe only for a new/reindexed collection. Native storage
is local; Compose mounts `backend_state:/data` and sets the path explicitly.
Changing the model, filtering rules, BM25 constants or dictionary requires a full
reindex into a fresh matching collection. R0 has no automatic migration/rebuild.

Tests block TCP/DNS by default, including when a real key exists in the environment.
Only `integration` tests may connect to the loopback port explicitly selected by
`QDRANT_TEST_URL`; OpenRouter remains blocked. New unit/adapter tests use
`httpx.MockTransport` for both provider and Qdrant, and test the installed spaCy
model locally. Never put paid smoke in pytest.

Explicit paid smoke (owner authorization and budget required):
`cd backend && uv run --env-file ../.env python scripts/smoke_embeddings.py`.
It embeds three PKO corpus excerpts recorded in golden-v1 and three questions,
then verifies a cache hit and shared PL sparse encoding. Raw PDF corpus is absent
from this worktree. Four requests maximum, bounded input and provider price ceiling,
no retry; reports only usage/cost and counts. Budget <0.20 USD per authorized run.
2026-11-29: 309 total tokens, usage.cost **0.00000309 USD**, all 1024-d vectors valid.
This checks transport and encoding, not retrieval quality or full PDF ingestion.

Current diagram: [editable source](architecture/idx-02-ing-04.architecture.json),
[HTML](architecture/idx-02-ing-04.html).

### Bezpieczne powiązanie BM25 i Qdrant

Słownik SQLite ma trwały UUID, a kolekcja Qdrant marker tej samej epoki (bez ACL i bez wektorów, niewidoczny w retrieval). Brak/inna epoka na niepustej kolekcji blokuje provisioning (`index_unavailable`). Przywróć zgodny komplet z backupu; nie usuwaj słownika ani markera w celu obejścia blokady. Starsze niepuste kolekcje bez markera wymagają świadomego reindexu. Na Render słownik musi żyć na trwałym dysku; ten etap nie wdraża Render. R0 dopuszcza jeden writer backendu; przed zapisem z wielu procesów potrzebne owner-scoped ID lub atomowy warunkowy zapis. Retry tego samego owner zachowuje chunk_id; obcy owner jest odrzucany przed kosztem embeddingu.

### Wyszukiwanie (stan po fazach I/J)

`POST /v1/search` domyślnie zwraca JSON. `Accept: text/event-stream` daje stage'e
(`bm25_knn`, `rrf`, `gemini_decisions`, `rerank`), jeden `result` i EOF.
Błąd po starcie streamu → `error` i EOF. Nie ma replay; bez automatycznych retry
płatnych wywołań. Nieobsługiwany Accept → 406. Walidacja pipeline → **422**;
inne błędne wejście → 400 bez odbijania danych; niedostępny indeks → 503 / SSE error.

**Lejek:** AG-01 (normalizacja zawsze; Haiku 5.5 bez reasoning tylko dla
`style=voice` albo po 0 trafieniach; D-127: rewrite po 0 trafieniach zamiast
reindeksu „poza EOG”) → BM25 ‖ kNN (top 30, ACL, D-129) → RRF (k=60 → top 30)
→ decider `noul` (Gemini Decisions, D-140; `none` przez
pole `pipeline`, D-123) → Cohere `rerank-5-pro` → top 5. `top_k` 1..30 (domyślnie 5),
wyjście i tak max 5 po reranku. Brak `pipeline` = dotychczasowy SimplyBot.
Opcjonalnie (D-126): `pipeline.agent.search_loop` (AG-02) i
`pipeline.agent.verify_grounding` (AG-03) — domyślnie `false`.

Niedostępny embedding → BM25 + `degraded=[embedding_unavailable]`. Timeout/brak
klucza decidera → `gemini_decisions_skipped`. Cohere fail →
`rerank_skipped`. Puste wyniki → abstain=true. History (max 5): rewrite
`standalone` gdy niepuste.

`?debug=true` → `trace` (kandydaci per etap, `query_rewrite`, bez treści chunków).
Langfuse: QA-01 / QA-15 (pełna treść w śladach, D-138). Monitoring błędów: opt-in Sentry, patrz [Monitoring i bezpieczeństwo](#monitoring-i-bezpieczenstwo-ops-01-gr-01).

Warm-up przy starcie (#231): spaCy/BM25, ping Qdrant, OpenRouter, jeden mały embed.
Odtwarzanie kolekcji: `docs/qdrant-restore.md` (OPS-02, alias).

Weryfikacja bez kosztów: `cd backend && QDRANT_TEST_URL=http://127.0.0.1:16333 uv run pytest`.

## Klucze API (AUTH-06)

Ustaw lokalnie `RAGGER_API_KEY_PEPPER` (≥32 znaki, np. `openssl rand -hex 32`; nie commituj).
Admin API (`/v1/admin/*`, kontrakt `docs/api/admin.openapi.yaml`): ustaw `RAGGER_DEV_ADMIN_SESSION` w `.env`
(cokolwiek losowego) i prześlij to samo w cookie `ragger_session` z UI (do czasu AUTH-02).

`cd backend && uv run ragger-admin group create support` →
`uv run ragger-admin key create --app simplybot --group support --scope read` (klucz pokazany raz) →
`key list | rotate KEY_ID | revoke KEY_ID`. API-04: z `RAGGER_API_KEY_PEPPER` ingest
wymaga `Authorization: Bearer` (read na odczycie, write na upload/kosz); bez pieprza R0 UI
zostaje otwarte. Search i answer używają tej samej bramki: Bearer przy pieprzu,
principal `local` bez pieprza (R0).

Rotacja: `key rotate KEY_ID [--grace SEKUNDY]` wystawia nowy klucz, a stary działa jeszcze przez okno przejściowe
(domyślnie `RAGGER_API_KEY_ROTATION_GRACE_SECONDS=300`; `--grace 0` = odwołanie od razu); `key revoke` kończy okno natychmiast.
Limity są w pamięci procesu (jeden worker w R3): `rate_limit_per_minute` per klucz oraz 10 nieudanych uwierzytelnień
na minutę per adres klienta (potem 429 bez sprawdzania klucza). Restart zeruje liczniki, a przy wielu workerach limit się
mnoży — znane ograniczenie do czasu wspólnego magazynu (np. Redis) przy skalowaniu. Za proxy adres klienta musi pochodzić
z zaufanego nagłówka (uvicorn `--proxy-headers`), inaczej wszyscy klienci dzielą jeden licznik.

### Korpus i ACL SimplyBota (Faza C)

Dokument widoczny dla klucza ma w Qdrant `group_ids` zawierające grupę aplikacji; ingest przez API nadaje `[]`,
więc klucz go nie widzi, dopóki owner nie nada grupy (bez ponownego embeddingu — tylko payload + SQLite):

```
cd backend
uv run ragger-admin seed simplybot                       # grupa+aplikacja+klucz read (klucz raz; ponowne wywołanie nie tworzy drugiego)
uv run ragger-admin corpus grant --group simplybot       # wszystkie dokumenty; albo --doc DOC_ID (powtarzalne)
SIMPLYBOT_API_KEY=… uv run python scripts/smoke_simplybot_search.py   # 1 search, top_k=3, exit 0 gdy ≥1 trafienie
```

Nowe uploady po `grant` nie dziedziczą grupy automatycznie z requestu (ingest nie przyjmuje tożsamości z ciała);
nadaj grupę poleceniem `corpus grant --doc` przed/po indeksowaniu — worker używa grup zapisanych w SQLite.
Smoke na prawdziwym korpusie wymaga klucza SimplyBot ustawionego lokalnie przez Filipa; agenci nie uruchamiają pełnego benchmarku.

### Admin UI (Faza B)

Panel „Admin” w frontendzie (`cd frontend && npm run dev`, proxy do backendu): lista aplikacji, przypisanie grup
(`PUT /v1/admin/keys/{id}/groups`), tworzenie grup i pierwszego klucza, sekcja **Prompty**
(`GET/PUT/DELETE /v1/admin/prompts` — nadpisania `answer` / `query_rewrite` / `query_normalize` / `decompose`
w SQLite; bez nadpisania obowiązuje plik z `prompts/`). Backend `/v1/admin/*` jest zamontowany
(PR #22, kontrakt: `docs/api/admin.openapi.yaml`); uwierzytelnienie sesją: ciasteczko `ragger_session`
po `POST /v1/admin/login` (albo równe `RAGGER_DEV_ADMIN_SESSION`).

### Zmienne admina i smoke (Faza D)

- `ADMIN_LOGIN`, `ADMIN_PASSWORD` (w `.env.example`; hasło jest tam puste, ustaw własne) — logowanie admina: `POST /v1/admin/login` ustawia cookie `ragger_session`, `POST /v1/admin/logout`;
  ustaw własne wartości lokalnie, nie commituj i nie wklejaj do czatu.
- Śledzenie: Langfuse Cloud (`LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` — `.env.example`). Sentry poza zakresem.
- Kolejność: `ragger-admin seed simplybot` → `corpus grant --group simplybot` → smoke SimplyBota (sekcja wyżej).
- Smoke jakości: tylko `ragger-bench run --golden golden/golden-smoke-1pct.yaml` (1 case, `docs/faza-a-smoke.md`).
  Agenci nie robią pełnego benchmarku — robi go właściciel ręcznie.

## IDX-06 — OpenRouter rerank

`OPENROUTER_API_KEY` (same key as embeddings/decider/answer) enables a single POST to
`https://openrouter.ai/api/v1/rerank`, model `cohere/rerank-5-pro`, after the decision stage. Only
ACL-scoped survivors' text and the query are sent; no history or document metadata.
The call has a 15 s timeout, no retries or redirects. No key, HTTP/timeout or malformed
response preserves decider/RRF order, caps output at five and reports `rerank_skipped`
in `degraded` and the opt-in trace. Empty survivors make no rerank request.
`top_k` remains accepted up to 30 for compatibility, but output is capped at five.
Successful fragment scores come from the rerank provider; `stages.rrf` retains original scores.
Both transports expose `rerank` timing; SSE emits a `rerank` stage.
Provider tests use MockTransport only; no paid smoke is required.
Reference: https://openrouter.ai/docs/api-reference/rerank

## API-02 / API-08 — Gemini answer and abstention

`POST /v1/answer` accepts the search JSON request and read-scoped Bearer key.
Retrieval completes with existing ACL before SSE starts; errors retain safe JSON
HTTP status. SSE emits `fragments` (SearchResponse), `answer` (text, abstain,
stub=false, sources, degraded, timings_ms), `done` (trace_id), then EOF. The fragments event
is sent before waiting for generation; the answer is buffered and validated,
not token streamed. `fragments.abstain` describes retrieval only.
`answer.timings_ms` exposes generation `ttft_ms` / `ttlt_ms` (HTTP first/last body
byte via streamed OpenRouter response; with `stream_tokens` they are client-side, from the
start of retrieval), `generation_ttft` (D-151: from sending the request to the answer model to its
first content token, with and without `stream_tokens`; absent when no token arrived or the
response was not streamed; a decomposed answer reports the first section that has one; part of
`ttlt_ms`, so never add it to other stages; also in Langfuse `llm` metadata and
`answer_outcome.stages_ms`), optional search `gemini_decisions` (decision-stage time for any decider, D-132/D-136), and end-to-end
`total_ms` from retrieval start through answer emission.

With candidates and `OPENROUTER_API_KEY`, one request uses
`google/gemini-3.8-flash` at OpenRouter chat/completions, max_tokens=1000,
HTTP timeout=15 s, no retries, redirects or provider fallback. The key is already
in `.env.example` and Compose; no new variables. Only query + top five authorized fragment texts enter the generation prompt;
when `section` is set on a fragment, the same heading path is sent as
`parent_section` (API-10 thin slice, small-to-big). History is not sent; ±1
neighbor chunks are not expanded (full D-102 benchmark variants remain future).

No candidates means `Nie wiem.` / abstain=true without calling the answer LLM,
even when a key exists. Salient query terms are not matched lexically against
fragment text before generation (retrieval + optional API-08 rerank score only).
Explicit model refusal also abstains. Missing key or HTTP
failure adds `answer_unavailable`; malformed/truncated output or missing/out-of-range
numbered citations adds `answer_invalid`. Both return safe `Nie wiem.` with no
sources, without leaking provider bodies or retrying.

Successful text contains citations `[n]`. `sources` maps each cited number to
server-selected chunk_id, doc_id, title and page; the model cannot supply metadata.
Validation checks references and output shape; it does not prove factual entailment
of every claim. No calibrated low-score threshold is added without golden evidence.
Tests use synthetic HTTP mocks only; no paid/full benchmark is part of this change.
Model reference: https://openrouter.ai/google/gemini-3.8-flash

### Sygnał wartości w rankingu (RG-EVIDENCE-RANKING)
Dla pytań o wartość (opłata, cena, prowizja, limit, „ile kosztuje”) `fuse(retrieval, query)` dodaje do wyniku RRF premię
do `EVIDENCE_WEIGHT` (0,008) fragmentom, które mają kwotę/stawkę **w tym samym wierszu** co pojęcia z pytania
(`ragger/evidence.py`; rdzenie 5-znakowe, odporne na odmianę). Premia jest ograniczona, nie zastępuje BM25/kNN, filtra decyzji ani
rerankingu; pytania bez intencji wartości i wywołania bez `query` działają jak wcześniej. Kontrakt `/v1` bez zmian.
Klient SimplyBota może po wdrożeniu zmniejszyć obejście `FEES_SEARCH_K` — po pomiarze na korpusie (osobna karta).
