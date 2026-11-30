from pathlib import Path

from ragger.config import Settings


def test_blank_optional_provider_configuration_is_usable(monkeypatch):
    for name in (
        "OPENROUTER_API_KEY",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "SENTRY_DSN",
    ):
        monkeypatch.setenv(name, "")
    settings = Settings()
    assert settings.openrouter_api_key.get_secret_value() == ""
    assert "synthetic-provider-key" not in repr(
        Settings(openrouter_api_key="synthetic-provider-key")
    )


def test_qdrant_url_can_be_overridden(monkeypatch):
    monkeypatch.setenv("QDRANT_URL", "http://qdrant:6333")
    assert str(Settings().qdrant_url) == "http://qdrant:6333/"


def test_data_paths_under_ragger_data_dir() -> None:
    settings = Settings(ragger_data_dir=Path("/data"))
    assert settings.pdfs_dir() == Path("/data/pdfs")
    assert settings.sqlite_path() == Path("/data/sqlite/ragger.db")


def test_admin_session_secret_prefers_dev_session(monkeypatch) -> None:
    monkeypatch.setenv("RAGGER_DEV_ADMIN_SESSION", "dev-session-value")
    monkeypatch.setenv("ADMIN_PASSWORD", "fallback-password12")
    settings = Settings()
    assert settings.admin_session_secret() == "dev-session-value"


def test_admin_session_secret_falls_back_to_admin_password(monkeypatch) -> None:
    monkeypatch.setenv("RAGGER_DEV_ADMIN_SESSION", "")
    monkeypatch.setenv("ADMIN_PASSWORD", "fallback-password12")
    settings = Settings()
    assert settings.admin_session_secret() == "fallback-password12"


def test_admin_login_from_env(monkeypatch) -> None:
    monkeypatch.setenv("ADMIN_LOGIN", "ops-admin")
    assert Settings().admin_login == "ops-admin"
