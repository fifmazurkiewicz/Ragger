from pathlib import Path

from pydantic import Field, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Environment only: the launcher explicitly chooses which .env file to load.
    model_config = SettingsConfigDict(extra="ignore")

    openrouter_api_key: SecretStr = SecretStr("")
    langfuse_public_key: SecretStr = SecretStr("")
    langfuse_secret_key: SecretStr = SecretStr("")
    langfuse_base_url: HttpUrl = HttpUrl("https://cloud.langfuse.com")
    sentry_dsn: SecretStr = SecretStr("")
    # AUTH-06: HMAC pepper of API-key hashes. Never in SQLite; losing it voids all keys.
    ragger_api_key_pepper: SecretStr = SecretStr("")
    # AUTH-06: seconds a rotated key keeps working (no-downtime key switch).
    ragger_api_key_rotation_grace_seconds: int = Field(default=300, ge=0)
    # Service API key (R3 AUTH); declared now so it is redacted.
    ragger_api_key: SecretStr = SecretStr("")
    # Interim admin UI session (AUTH-02): cookie `ragger_session` must match exactly.
    # When empty, /v1/admin/* always returns 401 until login is implemented.
    ragger_dev_admin_session: SecretStr = SecretStr("")
    qdrant_url: HttpUrl = HttpUrl("http://127.0.0.1:6333")
    # PDF + SQLite (SH-11, ADR 0001). Compose: wolumen ragger_data montowany jako /data.
    ragger_data_dir: Path = Path("/data")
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


def ensure_data_dirs(settings: Settings) -> None:
    from ragger.storage import ensure_data_dirs as _ensure

    _ensure(settings)
