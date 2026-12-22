"""Redact configured secrets from every log record (QA-24, D-116).

Exception messages from SDKs/HTTP clients can embed credentials (headers, DSNs).
A record factory sees all loggers, including third-party ones, before any handler.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from urllib.parse import urlsplit

from pydantic import SecretStr

from ragger.config import Settings

REDACTED = "[REDACTED]"
ACCESS_LOGGER = "uvicorn.access"
MIN_SECRET_LEN = 8  # shorter values would also mangle unrelated text


# Keys that are not ours to know in advance (client keys pasted into content).
_KEY_SHAPED = re.compile(
    r"rgr_[0-9a-f]{16}\.[A-Za-z0-9_-]+|\bsk-[A-Za-z0-9_-]{16,}|(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{16,}"
)


def redact_content(text: str, secrets: list[str]) -> str:
    """Configured secrets and anything key-shaped."""
    return _KEY_SHAPED.sub(REDACTED, redact(text, secrets))


def secret_values(settings: Settings) -> list[str]:
    # Every SecretStr field, so a newly added secret is covered without touching this.
    raw = [
        value.get_secret_value()
        for value in (getattr(settings, name) for name in type(settings).model_fields)
        if isinstance(value, SecretStr)
    ]
    dsn_key = urlsplit(settings.sentry_dsn.get_secret_value()).username or ""
    values = {v for v in (*raw, dsn_key) if len(v) >= MIN_SECRET_LEN}
    return sorted(values, key=len, reverse=True)  # longest first: DSN before its key


def redact(text: str, secrets: list[str]) -> str:
    for secret in secrets:
        text = text.replace(secret, REDACTED)
    return text


def install_log_redaction(settings: Settings) -> Callable[[], None]:
    """Install the record factory; returns a function that restores the previous one."""
    secrets = secret_values(settings)
    previous = logging.getLogRecordFactory()
    if not secrets:
        return lambda: None
    plain = logging.Formatter()

    def factory(*args: object, **kwargs: object) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        if record.name == ACCESS_LOGGER and isinstance(record.args, tuple):
            # uvicorn's AccessFormatter unpacks record.args (client, method, path, ...)
            # itself, so keep their shape and redact the string parts in place.
            record.args = tuple(
                redact(a, secrets) if isinstance(a, str) else a for a in record.args
            )
        else:
            record.msg = redact(record.getMessage(), secrets)
            record.args = None
        if record.exc_info and record.exc_info[0] is not None:
            record.exc_text = redact(plain.formatException(record.exc_info), secrets)
            record.exc_info = None
        return record

    logging.setLogRecordFactory(factory)
    return lambda: logging.setLogRecordFactory(previous)
