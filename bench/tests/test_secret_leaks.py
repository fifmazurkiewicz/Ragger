"""QA-24: the OpenRouter key never reaches ragger-bench stdout/stderr, logs or files (D-116)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from ragger_bench.cli import main

from .conftest import Corpus

# Same shape as backend/tests/secret_leak.py (the helper lives per package: no shared import path)
SECRETS = {
    "OPENROUTER_API_KEY": "sk-or-v1-QA24synthOpenRouterKey9f3c7a1d",
    "LANGFUSE_SECRET_KEY": "sk-lf-QA24synthSecret7d1a9e63",
    "SENTRY_DSN": "https://QA24synthsentrykey0a1b2c@o424242.ingest.sentry.io/4242424",
}
LEAKY = " ".join(SECRETS.values())


def _leaks(text: str) -> list[str]:
    return [
        part
        for secret in SECRETS.values()
        for part in (secret, *(secret[i : i + 12] for i in range(len(secret) - 11)))
        if part in text
    ]


def _provider(
    monkeypatch: pytest.MonkeyPatch, handler: Callable[[httpx.Request], httpx.Response]
) -> None:
    for name, value in SECRETS.items():
        monkeypatch.setenv(name, value)
    real_client = httpx.Client

    def offline_client(*args: object, **kwargs: object) -> httpx.Client:
        kwargs["transport"] = httpx.MockTransport(handler)  # never reach the network
        return real_client(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("ragger_bench.generate.httpx.Client", offline_client)


def _all_outputs(
    corpus: Corpus, capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> str:
    out = capfd.readouterr()
    files = "".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in Path(corpus.paths.root).rglob("*")
        if p.is_file()
    )
    return out.out + out.err + caplog.text + files


def _forbidden_401(request: httpx.Request) -> httpx.Response:
    assert request.headers["Authorization"] == f"Bearer {SECRETS['OPENROUTER_API_KEY']}"
    return httpx.Response(401, text=f"invalid key {LEAKY}")


def _network_error(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError(f"cannot reach host with {LEAKY}", request=request)


def _garbled_ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, text=f"not json {LEAKY}")


@pytest.mark.parametrize("handler", [_forbidden_401, _network_error, _garbled_ok])
def test_provider_failure_does_not_leak_secrets_into_any_bench_output(
    corpus: Corpus,
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    handler: Callable[[httpx.Request], httpx.Response],
) -> None:
    _provider(monkeypatch, handler)
    with caplog.at_level(logging.DEBUG):
        code = main(
            ["--root", str(corpus.paths.root), "generate", "--total", "3", "--max-calls", "3"]
        )
    assert code != 2  # reached the provider; did not abort on a missing key
    text = _all_outputs(corpus, capfd, caplog)
    assert "Budżet" in text  # the command really ran and printed its status
    assert not _leaks(text), f"secret fragment {_leaks(text)[0]!r} leaked"


def test_missing_key_message_names_the_variable_only(
    corpus: Corpus, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", SECRETS["LANGFUSE_SECRET_KEY"])
    assert main(["--root", str(corpus.paths.root), "generate"]) == 2
    out = capfd.readouterr()
    assert "OPENROUTER_API_KEY" in out.err
    assert not _leaks(out.out + out.err)
