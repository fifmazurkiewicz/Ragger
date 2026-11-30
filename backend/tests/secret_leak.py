"""Shared helper for secret-leak tests (QA-24, D-116).

Synthetic secrets are put in the environment; every observable output (logs, stdout,
HTTP bodies, SSE frames) must contain neither a secret nor any fragment of it.
TODO(API-11): codex adds /v1/search cases (JSON error bodies, SSE `error` events,
403 security log) by calling `assert_no_leak` on those outputs; see
.agent/context/changes/qa-24-secret-leaks/progress.md.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Iterator
from contextlib import contextmanager

import pytest

SECRETS: dict[str, str] = {
    "COHERE_API_KEY": "QA24synthCohereKey9b8a7c6d5e4f",
    "OPENROUTER_API_KEY": "sk-or-v1-QA24synthOpenRouterKey9f3c7a1d",
    "LANGFUSE_PUBLIC_KEY": "pk-lf-QA24synthPublic5b8e2c40",
    "LANGFUSE_SECRET_KEY": "sk-lf-QA24synthSecret7d1a9e63",
    "SENTRY_DSN": "https://QA24synthsentrykey0a1b2c@o424242.ingest.sentry.io/4242424",
    "RAGGER_API_KEY_PEPPER": "QA24synthPepper9a8b7c6d5e4f3210abcd",
    "RAGGER_API_KEY": "rgr-QA24synthApiKey6c4f8b20",
}
FRAGMENT_LEN = 12  # long enough not to match plain words such as "OpenRouter"


def fragments(secret: str, size: int = FRAGMENT_LEN) -> Iterator[str]:
    """The secret and every `size`-char window of it (high-entropy parts only)."""
    yield secret
    for i in range(len(secret) - size + 1):
        yield secret[i : i + size]


def find_leaks(text: str, secrets: Iterable[str] = SECRETS.values()) -> list[str]:
    return [part for secret in secrets for part in fragments(secret) if part in text]


def assert_no_leak(text: str, where: str) -> None:
    leaks = find_leaks(text)
    assert not leaks, f"secret fragment {leaks[0]!r} leaked into {where}"


def set_secret_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in SECRETS.items():
        monkeypatch.setenv(name, value)


@contextmanager
def capture_all_logs(caplog: pytest.LogCaptureFixture) -> Iterator[None]:
    """DEBUG on the root logger, so any third-party record is captured too."""
    with caplog.at_level(logging.DEBUG):
        yield


def logs_text(caplog: pytest.LogCaptureFixture) -> str:
    # record.exc_text / getMessage cover formatted tracebacks and interpolated args
    return "\n".join(
        f"{r.name} {r.getMessage()} {caplog.handler.format(r)}" for r in caplog.records
    )
