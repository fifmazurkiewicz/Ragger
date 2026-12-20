"""RG-sentry-monitoring: wyłączony domyślnie; zdarzenie bez treści; bez sieci."""

import json

import pytest
from pydantic import SecretStr

from ragger.config import Settings
from ragger.monitoring import init_monitoring, scrub_event

SECRET_TEXT = "PESEL 44051401359 opłata za kartę"
DSN = "https://publickey1234567890@o1.ingest.invalid/42"


def test_disabled_without_dsn() -> None:
    assert init_monitoring(Settings(sentry_dsn=SecretStr(""))) is False


def test_scrub_keeps_only_allowlisted_metadata() -> None:
    event = {
        "event_id": "e1",
        "level": "error",
        "environment": "prod",
        "request": {"url": "https://x/?q=" + SECRET_TEXT, "data": SECRET_TEXT},
        "user": {"email": "a@b.invalid"},
        "extra": {"query": SECRET_TEXT},
        "breadcrumbs": {"values": [{"message": SECRET_TEXT}]},
        "logentry": {"message": SECRET_TEXT},
        "exception": {
            "values": [
                {
                    "type": "ValueError",
                    "module": "builtins",
                    "value": SECRET_TEXT,
                    "stacktrace": {
                        "frames": [
                            {
                                "module": "ragger.search",
                                "function": "retrieve",
                                "lineno": 10,
                                "in_app": True,
                                "abs_path": "/Users/filip/secret/search.py",
                                "vars": {"query": SECRET_TEXT},
                                "context_line": SECRET_TEXT,
                            }
                        ]
                    },
                }
            ]
        },
    }

    clean = scrub_event(event)

    assert clean is not None
    dumped = json.dumps(clean)
    for forbidden in (
        SECRET_TEXT,
        "PESEL",
        "a@b.invalid",
        "/Users/",
        "vars",
        "request",
    ):
        assert forbidden not in dumped
    assert clean["exception"]["values"][0]["stacktrace"]["frames"] == [
        {
            "module": "ragger.search",
            "function": "retrieve",
            "lineno": 10,
            "in_app": True,
        }
    ]
    assert clean["environment"] == "prod"


def test_scrub_fails_closed_on_malformed_event() -> None:
    assert scrub_event({"exception": {"values": [{"stacktrace": 5}]}}) is None


def test_outbound_event_from_real_sdk_has_no_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentry_sdk = pytest.importorskip("sentry_sdk")
    from sentry_sdk.transport import Transport

    sent: list[bytes] = []

    class Capture(Transport):
        def capture_envelope(self, envelope) -> None:  # noqa: ANN001
            sent.append(envelope.serialize())

    real_init = sentry_sdk.init
    monkeypatch.setattr(
        sentry_sdk, "init", lambda **kw: real_init(**kw, transport=Capture())
    )
    assert init_monitoring(
        Settings(sentry_dsn=SecretStr(DSN), sentry_environment="test")
    )

    secret_query = SECRET_TEXT
    try:
        local_secret = secret_query  # noqa: F841 - nie może trafić do zdarzenia
        raise RuntimeError(secret_query)
    except RuntimeError:
        sentry_sdk.capture_exception()
    sentry_sdk.flush()
    sentry_sdk.get_client().close()

    payload = b"".join(sent).decode()
    assert payload  # zdarzenie wyszło
    assert "RuntimeError" in payload
    for forbidden in (SECRET_TEXT, "PESEL", "local_secret", "/Users/"):
        assert forbidden not in payload
