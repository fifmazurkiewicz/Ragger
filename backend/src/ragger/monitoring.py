"""RG-sentry-monitoring: opcjonalny Sentry, domyślnie wyłączony (bez `SENTRY_DSN`).

Wysyłamy wyłącznie metadane techniczne (allowlista): typ i moduł wyjątku, ramki stosu
(moduł, funkcja, linia), poziom, środowisko, wydanie. Nigdy: treść zapytań i dokumentów,
komunikaty wyjątków, zmienne lokalne, żądania/odpowiedzi, nagłówki, ścieżki bezwzględne,
breadcrumbs, dane użytkownika. Tracing, profiling, replay i logi są wyłączone.
Awaria monitoringu nigdy nie psuje działania usługi.
"""

from __future__ import annotations

import logging
from typing import Any

from ragger.config import Settings

_LOG = logging.getLogger(__name__)
_FRAME_KEYS = ("module", "function", "lineno", "in_app")


def scrub_event(event: dict[str, Any], _hint: object = None) -> dict[str, Any] | None:
    """Zbuduj zdarzenie od zera z dozwolonych pól; wszystko inne odpada."""
    try:
        clean: dict[str, Any] = {
            key: event[key]
            for key in ("event_id", "timestamp", "level", "platform", "release")
            if key in event
        }
        environment = event.get("environment")
        if isinstance(environment, str):
            clean["environment"] = environment
        values = []
        for exc in (event.get("exception") or {}).get("values", []):
            frames = [
                {k: f[k] for k in _FRAME_KEYS if k in f}
                for f in (exc.get("stacktrace") or {}).get("frames", [])
                if isinstance(f, dict)
            ]
            item: dict[str, Any] = {
                "type": exc.get("type"),
                "module": exc.get("module"),
            }
            if frames:
                item["stacktrace"] = {"frames": frames}
            values.append(item)
        if values:
            clean["exception"] = {"values": values}
        return clean
    except Exception:  # noqa: BLE001 - fail closed: lepiej zgubić zdarzenie niż wysłać treść
        return None


def init_monitoring(settings: Settings) -> bool:
    """Włącz Sentry tylko, gdy właściciel ustawił DSN. Zwraca, czy włączono."""
    dsn = settings.sentry_dsn.get_secret_value().strip()
    if not dsn:
        return False
    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration
        from sentry_sdk.integrations.logging import LoggingIntegration
        from sentry_sdk.integrations.starlette import StarletteIntegration

        sentry_sdk.init(
            dsn=dsn,
            environment=settings.sentry_environment or None,
            release=settings.sentry_release or None,
            include_local_variables=False,
            include_source_context=False,
            max_breadcrumbs=0,
            traces_sample_rate=0.0,
            default_integrations=False,
            integrations=[
                StarletteIntegration(),
                FastApiIntegration(),
                LoggingIntegration(level=None, event_level=None),
            ],
            before_send=scrub_event,  # type: ignore[arg-type]
        )
    except Exception:  # noqa: BLE001 - monitoring nie może zepsuć startu
        _LOG.warning("monitoring_init_failed")
        return False
    return True
