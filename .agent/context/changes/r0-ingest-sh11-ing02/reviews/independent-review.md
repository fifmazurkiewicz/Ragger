Dyspozycja koordynatora: REV-01…REV-05 Fix now; REV-06 jako wymaganie ING-01 zapisane w progress.md; REV-07…REV-08 Fix now.

# Review: SH-11 + ING-02 (`origin/feat/r0-ingest`, commit 8a68ad1)

**Verdict: revise.** The architecture is sound: the shared `ragger_docling` package, lazy imports, and `ingest_pdf` as a pure function. Two things block "Done" for ING-02 and SH-11: a mismatch with D-24 (no OCR) and the Docker build setup. I did not checkout the branch, commit or push. I read the diff with `git show` and ran one runtime check described under REV-04.

## Findings, most serious first

**REV-01 · major · `packages/ragger-docling/src/ragger_docling/convert.py:13-21`, `docs/development.md` (Ingest section)**
- **Problem:** `DocumentConverter()` runs with default options, and I confirmed `PdfPipelineOptions().do_ocr == True` in the installed Docling 2.154.0. The docs and commit claim "no OCR, D-24", but OCR (rapidocr, which is in the lock file) is on.
- **Failure scenario:** The product's ingest takes the slow OCR path that D-24 rejected. The bench cache was built the same way, so the OCR-vs-no-OCR comparison planned as a benchmark variant would compare OCR against OCR.
- **Fix:** Pick one. Either pass `PdfPipelineOptions(do_ocr=False)` and re-extract the bench pages, or keep the default and fix the claim. Prefer the first, with an `ocr: bool` parameter on `convert_pdf` so that benchmark variant can use it.
- **Tests:** Add a test that asserts the option is applied.

**REV-02 · major · `docker-compose.yml:9-11`, `backend/Dockerfile`, `backend/.dockerignore`**
- **Problem:** The build context moved from `./backend` to the repo root, but there is no root `.dockerignore`. `backend/.dockerignore` no longer applies, because BuildKit reads `.dockerignore` from the context root or `backend/Dockerfile.dockerignore`.
- **Failure scenario:** `docker compose up --build` sends `.git`, `dane/` (43 MB), `frontend/node_modules`, `bench/.venv`, `backend/.venv` and any local `.env*` to the daemon. Builds slow down, and local secrets reach the build context.
- **Fix:** Add a root `.dockerignore`, or `backend/Dockerfile.dockerignore`, covering the same entries plus `dane`, `.git`, `**/.venv`, `**/node_modules` and `.env*`.

**REV-03 · major · `backend/Dockerfile`, `backend/uv.lock`**
- **Problem:** `uv sync --group ingest` pulls torch plus about 15 `nvidia-*` CUDA packages and triton on Linux, so the image grows by several GB. The implementer's own review notes the size increase but marks it "acceptable" without measuring it. `docker build` was not run; only `docker compose config` was.
- **Failure scenario:** A slow build and a large image on Render (the AGENTS.md default backend host). Also, `COPY src` comes before `uv sync`, so every code change reinstalls the whole multi-GB dependency set. Docling also downloads its models from Hugging Face at first use, into a cache that is neither on the volume nor in the image. So every new container re-downloads them, and an offline start fails.
- **Fix:**
  - Use CPU-only torch via a `[[tool.uv.index]]` with `explicit = true`.
  - Run `uv sync --no-install-project` before copying `src`.
  - Set `HF_HOME` to a path under `/data` or pre-download the models at build time.
  - Actually run `docker build` and report the image size.

**REV-04 · major · `bench/src/ragger_bench/extract.py:32-37` (refactor equivalence)**
- **Problem:** The old code returned exactly the pages `1..page_count` from the manifest, with an empty string where a page was missing. The new code returns every page in `document.pages`, and raises `ValueError` for any page the manifest expects but Docling did not return.
- **Verification:** I ran the new `ragger_docling` module (`git show` into the scratchpad) with `bench/.venv`, which has Docling 2.154.0, on `12-tabela-nr-7…pdf` and compared the result with `bench/corpus/pages/…12-….json`. The output is identical (`{1: True}`). That is one 1-page document, so it does not prove equivalence for multi-page or edge-case PDFs. I did not re-extract the whole corpus.
- **Failure scenario:** If Docling returns more pages than the manifest lists, the cache gets extra pages. A page Docling skips now aborts the whole extract where it used to yield an empty page.
- **Fix:** Return `{n: pages[n] for n in range(1, page_count+1)}` to restore the old shape. Then re-run `extract --force` on 3–5 multi-page documents and diff the results against the cache. Record the outcome in `progress.md`.
- **Related, minor:** The module-level `from ragger_docling.convert import …` loses the friendly "uv sync --extra extract" error. Without the extra you get a bare `ModuleNotFoundError`.

**REV-05 · major · `backend/tests/test_ingest_docling.py`, `.github/workflows/ci.yml`**
- **Problem:** CI runs `uv sync --frozen` without the `ingest` group. The tests also skip when `dane/PKOBP` is missing, and that corpus is outside git.
- **Failure scenario:** The ING-02 tests never run in CI, so a break in `ingest_pdf` or in the `ragger_docling` conversion goes green. The roadmap marks ING-02 "Done" on local evidence only. The review's evidence line ("8 passed … actually docling installed from previous sync?") is unresolved and shows the implementer did not establish whether the tests actually ran.
- **Test weakness:** `assert "##" in result.markdown or "#" in result.markdown` is tautological. Nothing tests `FileNotFoundError`, the empty or corrupted PDF case, `RAGGER_DATA_DIR` read from the environment, or page 0 for tables without provenance.
- **Fix:**
  - Add a small synthetic PDF fixture checked into the repo, so a CI job with the `ingest` group can run the tests.
  - Assert a concrete heading and a known table cell.
  - Add the missing-file test and a settings test that uses `monkeypatch.setenv`.
  - Or mark the roadmap row "Done (local)" and say CI does not cover it.

**REV-06 · minor→major for ING-01 · volume `ragger_data` (`config.py`, `docker-compose.yml`, `Dockerfile`)**
- **Problem:** Nothing creates `pdfs/` or `sqlite/`. `pdfs_dir()` and `sqlite_path()` only join paths, and there is no `mkdir` helper. No filename or `..` handling exists yet, so there is no traversal protection to review. This commit has no upload code.
- **Failure scenario:** The container runs as root and the named volume is root-owned. Later, ING-01 builds `pdfs_dir() / upload.filename`, and a name like `../../etc/x` escapes the directory. The default `/data` is also unusable outside Docker, for example on macOS where `/` is read-only, and `.env.example` sets `/data`, which contradicts the "native dev: set it elsewhere" advice.
- **Fix:**
  - Add an `ensure_data_dirs()` helper that creates both directories with `mkdir(parents=True, exist_ok=True)`.
  - Store files as `{uuid}.pdf` and keep the original name only in SQLite.
  - Check that the resolved path stays under `ragger_data_dir`.
  - Add a non-root `USER` with a `chown` on `/data`.
  - Fix the `.env.example` comment.
  - Record the ING-01 requirement in `progress.md`.

**REV-07 · minor · `backend/src/ragger/ingest/docling.py:25-41`**
- **Problem:** `ingest_pdf` is synchronous and CPU-heavy. `tables_markdown` returns page `0` when a table has no provenance, but the test asserts `page >= 1`.
- **Failure scenario:** If ING-01 calls it from an `async` endpoint without a thread or process pool, it blocks the event loop, so health checks fail while a PDF is converting. A table with page 0 produces a bad citation page.
- **Fix:** Note in the docstring that it must be run off the event loop, for example with `asyncio.to_thread` or a worker. Drop tables with no page, or keep the page unknown instead of 0.

**REV-08 · minor · small things**
- **Files:** `backend/Dockerfile`, `packages/ragger-docling/pyproject.toml`, `__init__.py` and `convert.py` all lack a trailing newline.
- **Dead config:** `packages/ragger-docling/pyproject.toml` has a mypy/ruff section that nothing runs. CI does not lint the package.
- **`ingest` group:** It is not declared in `[tool.uv] default-groups`, which is fine, but `docs/development.md` should say that CI does not install it.

## Checks that passed
- **Dependency pinning:** `docling==2.154.0` is identical in the package and in both lock files.
- **Lock files:** The bench lock records `ragger-docling` only under the `extract` extra, so bench CI (`uv sync --locked`) does not install Docling or torch. The CLI imports `extract` lazily, so bench tests do not need Docling.
- **Backend CI:** The `ingest` group is not in the default groups, so CI does not install Docling either. The cost of that is REV-05.
- **Scope:** No SQLite, endpoints or chunk schema were added. The change matches the SH-11 and ING-02 rows in the roadmap and ADR 0001 (`ragger_data` volume mounted at `/data`).
- **Review independence:** The implementation review in the branch is a self-review. The branch note says so, which complies with the AGENTS.md rule to disclose that.

I did not review the second commit (6d626e1, ING-03), because the review was scoped to 8a68ad1.

**Verdict: revise.** Fix REV-01 through REV-05 before this is called Done. REV-06 can be a documented requirement for ING-01.
