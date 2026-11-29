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
