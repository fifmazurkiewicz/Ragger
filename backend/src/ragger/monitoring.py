"""Sentry error monitoring (OPS-01, D-42).

Off unless SENTRY_DSN is set. Events are rebuilt from an allowlist of technical
metadata (exception types, module/function/line, static codes, provider name), so
queries, document text, headers, request bodies, local variables, exception
messages and file paths can never leave the process. Replay, profiling, tracing,
breadcrumbs and log forwarding are off. Monitoring failures never break the app.
"""

from __future__ import annotations

import logging
from typing import Any, Literal

import sentry_sdk
from sentry_sdk.types import Event, Hint

from ragger.config import Settings

LOGGER = logging.getLogger(__name__)

Provider = Literal["openrouter", "qdrant"]
_TAGS = frozenset({"component", "provider", "error_code", "stage"})
_FRAME_KEYS = ("module", "function", "lineno", "in_app")
# Test seam: tests install a capturing/discarding transport so nothing hits the network.
_transport: Any = None


def _scrub_frame(frame: dict[str, Any]) -> dict[str, Any]:
    return {k: frame[k] for k in _FRAME_KEYS if k in frame}


def _scrub_exception(value: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "type": str(value.get("type", "Exception")),
        "module": value.get("module"),
        "mechanism": {"type": "generic", "handled": True},
    }
    frames = (value.get("stacktrace") or {}).get("frames") or []
    if frames:
        out["stacktrace"] = {"frames": [_scrub_frame(f) for f in frames]}
    return out  # no "value": messages may embed content or credentials


def scrub_event(event: Event, _hint: Hint | None = None) -> Event | None:
    """before_send: allowlist rebuild. Anything not listed here is dropped."""
    try:
        clean: dict[str, Any] = {
            "event_id": event.get("event_id"),
            "timestamp": event.get("timestamp"),
            "platform": "python",
            "level": event.get("level", "error"),
            "release": event.get("release"),
            "environment": event.get("environment"),
            "sdk": event.get("sdk"),
            "fingerprint": event.get("fingerprint"),
            "tags": {k: v for k, v in (event.get("tags") or {}).items() if k in _TAGS},
        }
        if "message" in event and isinstance(event["message"], str):
            clean["message"] = event["message"]  # only our static codes (see below)
        values = (event.get("exception") or {}).get("values") or []
        if values:
            clean["exception"] = {"values": [_scrub_exception(v) for v in values]}
        return clean  # type: ignore[return-value]
    except Exception:  # fail closed: drop the event rather than risk a leak
        return None


def init_monitoring(settings: Settings) -> bool:
    """Returns True when Sentry is active. PII defaults are off (SDK default)."""
    dsn = settings.sentry_dsn.get_secret_value()
    if not dsn:
        return False
    try:
        sentry_sdk.init(
            dsn=dsn,
            release=settings.sentry_release or None,
            environment=settings.sentry_environment,
            default_integrations=False,
            auto_enabling_integrations=False,
            integrations=[],
            traces_sample_rate=0,
            profiles_sample_rate=0,
            enable_logs=False,
            max_breadcrumbs=0,
            include_local_variables=False,
            include_source_context=False,
            server_name="",
            max_request_body_size="never",
            before_send=scrub_event,
            before_breadcrumb=lambda *_a, **_k: None,
            transport=_transport,
        )
    except Exception:
        LOGGER.warning("Sentry init failed; monitoring disabled")
        return False
    return True


def shutdown_monitoring() -> None:
    try:
        sentry_sdk.flush(timeout=2)
        client = sentry_sdk.get_client()
        if client.is_active():
            client.close(timeout=2)
    except Exception:
        LOGGER.warning("Sentry shutdown failed")


def _send(*, tags: dict[str, str], exc: BaseException | None, message: str) -> None:
    try:
        if not sentry_sdk.get_client().is_active():
            return
        with sentry_sdk.new_scope() as scope:
            for key, value in tags.items():
                scope.set_tag(key, value)
            scope.fingerprint = [message, *tags.values()]
            if exc is not None:
                sentry_sdk.capture_exception(exc)
            else:
                sentry_sdk.capture_message(message, level="error")
    except Exception:
        LOGGER.warning("Sentry capture failed")


def capture_unexpected(exc: BaseException, *, component: str) -> None:
    """An unhandled failure; only the exception type and stack metadata are sent."""
    _send(tags={"component": component}, exc=exc, message="unexpected_error")


def capture_job_failure(
    code: str, *, stage: str, exc: BaseException | None = None
) -> None:
    """Terminal ingest job failure caused by the service (not by bad user input)."""
    _send(
        tags={"component": "ingest", "stage": stage, "error_code": code},
        exc=exc,
        message=f"ingest_job_failed:{code}",
    )


def capture_provider_unavailable(provider: Provider, *, code: str) -> None:
    """OpenRouter/Qdrant unreachable: a technical error, never any request content."""
    _send(
        tags={"component": "provider", "provider": provider, "error_code": code},
        exc=None,
        message=f"provider_unavailable:{provider}",
    )
