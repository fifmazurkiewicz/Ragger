from pathlib import Path

from pydantic import HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Environment only: the launcher explicitly chooses which .env file to load.
    model_config = SettingsConfigDict(extra="ignore")

    openrouter_api_key: SecretStr = SecretStr("")
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")
    langfuse_base_url: HttpUrl = HttpUrl("https://cloud.langfuse.com")
    sentry_dsn: SecretStr = SecretStr("")
    qdrant_url: HttpUrl = HttpUrl("http://127.0.0.1:6333")
    bm25_dictionary_path: Path = Path(".data/bm25.sqlite3")
