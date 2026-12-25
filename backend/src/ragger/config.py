from pathlib import Path

from pydantic import AliasChoices, Field, HttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Environment only: the launcher explicitly chooses which .env file to load.
    model_config = SettingsConfigDict(extra="ignore", populate_by_name=True)

    cohere_api_key: SecretStr = SecretStr("")
    openrouter_api_key: SecretStr = SecretStr("")
    langfuse_public_key: SecretStr = SecretStr("")
    langfuse_secret_key: SecretStr = SecretStr("")
    langfuse_base_url: HttpUrl = HttpUrl("https://cloud.langfuse.com")
    sentry_dsn: SecretStr = SecretStr("")  # puste = monitoring wyłączony (OPS-01)
    sentry_environment: str = ""
    sentry_release: str = ""
    # AUTH-06: HMAC pepper of API-key hashes. Never in SQLite; losing it voids all keys.
    ragger_api_key_pepper: SecretStr = SecretStr("")
    # RG-rate-limits-quotas: dzienny budżet kosztu LLM na klucz, USD/UTC (0 = brak).
    ragger_daily_cost_budget_usd: float = Field(default=0.0, ge=0)
    # AUTH-06: seconds a rotated key keeps working (no-downtime key switch).
    ragger_api_key_rotation_grace_seconds: int = Field(default=300, ge=0)
    # Service API key (R3 AUTH); declared now so it is redacted.
    ragger_api_key: SecretStr = SecretStr("")
    # Comma-separated extra group slugs the env key is granted at startup (additive).
    ragger_api_key_groups: str = ""
    # Scopes of the env key, comma-separated: read, write, groups, logs.
    # Empty = read,write.
    ragger_api_key_scopes: str = ""
    # Interim admin UI session (AUTH-02): cookie `ragger_session` must match exactly.
    # When empty, /v1/admin/* always returns 401 until login is implemented.
    # ADMIN_PASSWORD wypełnia session, jeśli RAGGER_DEV_ADMIN_SESSION jest puste.
    ragger_dev_admin_session: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices(
            "RAGGER_DEV_ADMIN_SESSION",
            "ragger_dev_admin_session",
        ),
    )
    # Login admina (AUTH-02); na razie tylko dokumentacja / przyszły login form.
    admin_login: str = Field(
        default="",
        validation_alias=AliasChoices("ADMIN_LOGIN", "admin_login"),
    )
    admin_password: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("ADMIN_PASSWORD", "admin_password"),
    )

    @field_validator("ragger_api_key_scopes")
    @classmethod
    def _known_api_key_scopes(cls, value: str) -> str:
        from ragger.auth.keys import SCOPES

        bad = [
            s for s in (p.strip() for p in value.split(",")) if s and s not in SCOPES
        ]
        if bad:
            raise ValueError(
                f"RAGGER_API_KEY_SCOPES: unknown scope {bad[0]!r}; "
                f"allowed: {', '.join(SCOPES)}"
            )
        return value

    def admin_session_secret(self) -> str:
        """Wartość cookie `ragger_session` (DEV session albo ADMIN_PASSWORD)."""
        return (
            self.ragger_dev_admin_session.get_secret_value().strip()
            or self.admin_password.get_secret_value().strip()
        )

    # API-08: below this best Cohere score the answer LLM is skipped and Ragger says
    # "Nie wiem." Unset = off. The value needs calibration on the must_abstain cases
    # of the golden set (owner-run benchmark); there is no built-in default.
    answer_min_rerank_score: float | None = Field(default=None, ge=0, le=1)
    # F3: wall-clock budget of one `/v1/answer` voice turn (`style=voice`), counted
    # from request entry. Past it the answer frame degrades to `answer_timeout`.
    answer_voice_budget_s: float = Field(default=6.0, gt=0, le=30)

    # AG-01: single-turn query normalisation before BM25/kNN. The budget is soft:
    # a slower rewrite is logged and flagged in the debug trace, never aborted.
    query_normalize_enabled: bool = True
    query_rewrite_soft_budget_s: float = Field(default=1.5, gt=0, le=30)

    # D-128: decision stage (Gemini Decisions). 5 s is a soft budget (flag
    # only); this hard limit is the only point where the stage is skipped (timeout).
    decision_hard_limit_s: float = Field(default=15.0, gt=0, le=120)

    # D-148: „Analizuj i reindeksuj” — sesja dialogowa na grupie. Domyślnie wyłączona.
    analyze_reindex_enabled: bool = False
    # Generator tani, weryfikator z INNEJ rodziny; ten sam model w obu rolach = 422.
    analyze_reindex_model: str = "anthropic/claude-haiku-5-5"
    analyze_reindex_verifier_model: str = "google/gemini-3.8-flash"
    # Sufit twardego limitu kosztu sesji (USD); `max_cost_usd` go nie przekroczy.
    analyze_reindex_max_cost_usd: float = Field(default=5.0, gt=0)

    # D-129: per-list retrieval depth for BM25 and kNN before RRF (was 50).
    retrieval_top_k: int = Field(default=30, ge=1, le=100)

    qdrant_collection_alias: str | None = None
    # RG-experiments-runner (B-2): own collection for an experiment backend, so a lab
    # run never touches the shared one. Unset = the contract collection.
    qdrant_collection: str | None = Field(
        default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$"
    )
    # RG-experiments-runner (B-6): how many results the rerank stage keeps; /v1/search
    # returns at most min(top_k, rerank_top_n). Default 5 = the published behavior.
    # /v1/simplybot/search ignores it: rerank keeps top_k (D-146).
    rerank_top_n: int = Field(default=5, ge=1, le=30)
    # RG-experiments-runner (B-1): max characters of one text chunk (tables unaffected).
    chunk_max_text_chars: int = Field(default=1500, ge=200, le=8000)
    # D-144: OCR broken-text-layer pages when the chunker drops many garbled paragraphs.
    ingest_ocr_repair: bool = True
    qdrant_url: HttpUrl = HttpUrl("http://127.0.0.1:6333")
    # PDF + SQLite (SH-11, ADR 0001). Compose: wolumen ragger_data montowany jako /data.
    ragger_data_dir: Path = Path("/data")
    # Also write the structured logs to $RAGGER_DATA_DIR/logs/ragger.jsonl (rotated).
    ragger_log_file: bool = False
    # BM25 dictionary; defaults under ragger_data_dir (keep with Qdrant collection).
    bm25_dictionary_path: Path | None = None

    def pdfs_dir(self) -> Path:
        return self.ragger_data_dir / "pdfs"

    def sqlite_path(self) -> Path:
        return self.ragger_data_dir / "sqlite" / "ragger.db"

    def resolved_bm25_dictionary_path(self) -> Path:
        if self.bm25_dictionary_path is not None:
            return self.bm25_dictionary_path
        return self.ragger_data_dir / "sqlite" / "bm25.sqlite3"

    ragger_bench_reports_dir: Path | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "RAGGER_BENCH_REPORTS_DIR",
            "ragger_bench_reports_dir",
        ),
    )
    ragger_bench_root: Path | None = Field(
        default=None,
        validation_alias=AliasChoices("RAGGER_BENCH_ROOT", "ragger_bench_root"),
    )
    # RG-manifest-titles: bank manifest (title/url per sha256). New uploads whose hash
    # is listed take title + source metadata from it; unset = filename/file title.
    ragger_manifest_path: Path | None = Field(
        default=None,
        validation_alias=AliasChoices("RAGGER_MANIFEST_PATH", "ragger_manifest_path"),
    )
    ragger_smoke_backend_url: str = Field(
        default="http://127.0.0.1:8000",
        validation_alias=AliasChoices(
            "RAGGER_SMOKE_BACKEND_URL",
            "ragger_smoke_backend_url",
        ),
    )

    def resolved_bench_root(self) -> Path:
        if self.ragger_bench_root is not None:
            return self.ragger_bench_root
        return Path(__file__).resolve().parents[3] / "bench"

    def resolved_bench_reports_dir(self) -> Path:
        if self.ragger_bench_reports_dir is not None:
            return self.ragger_bench_reports_dir
        return self.resolved_bench_root() / "reports"

    def resolved_smoke_backend_url(self) -> str:
        return self.ragger_smoke_backend_url.strip() or "http://127.0.0.1:8000"


def ensure_data_dirs(settings: Settings) -> None:
    from ragger.storage import ensure_data_dirs as _ensure

    _ensure(settings)
