"""Log redaction must not break uvicorn's access log (it formats from record.args)."""

from __future__ import annotations

import io
import logging

import pytest
from secret_leak import SECRETS, set_secret_env
from uvicorn.logging import AccessFormatter

from ragger.config import Settings
from ragger.logging_safety import REDACTED, install_log_redaction

ACCESS_FORMAT = '%(client_addr)s - "%(request_line)s" %(status_code)s'


@pytest.fixture()
def access_log(monkeypatch: pytest.MonkeyPatch):
    set_secret_env(monkeypatch)
    restore = install_log_redaction(Settings())
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(AccessFormatter(ACCESS_FORMAT, use_colors=False))
    logger = logging.getLogger("uvicorn.access")
    logger.addHandler(handler)
    previous_level = logger.level
    logger.setLevel(logging.INFO)

    def fail(record: logging.LogRecord) -> None:
        # logging swallows handler errors by default; make them fail the test.
        raise RuntimeError("access log formatting failed")

    handler.handleError = fail  # type: ignore[method-assign]
    try:
        yield stream
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)
        restore()


def test_access_log_line_is_formatted_and_secret_in_path_is_redacted(
    access_log,
) -> None:
    secret = SECRETS["RAGGER_API_KEY"]
    logging.getLogger("uvicorn.access").info(
        '%s - "%s %s HTTP/%s" %d',
        "127.0.0.1:5000",
        "GET",
        f"/v1/search?key={secret}",
        "1.1",
        200,
    )
    line = access_log.getvalue()
    assert "GET /v1/search?key=" + REDACTED + ' HTTP/1.1" 200' in line
    assert secret not in line
