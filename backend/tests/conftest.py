"""No paid network in tests. Only explicit Qdrant integration may use TCP."""

import os
import socket
from urllib.parse import urlsplit

import pytest
import sentry_sdk
from sentry_sdk.transport import Transport

from ragger import monitoring


@pytest.fixture(autouse=True)
def block_network(request, monkeypatch):
    # Docling in backend-ingest CI may fetch pinned HF weights once (ING-02 job).
    if request.module and request.module.__name__ == "test_ingest_docling_ci":
        return
    original = socket.socket.connect
    original_ex = socket.socket.connect_ex
    original_sendto = socket.socket.sendto
    original_resolve = socket.getaddrinfo
    target = urlsplit(os.environ.get("QDRANT_TEST_URL", ""))
    allowed = None
    if request.node.get_closest_marker("integration") and target.hostname:
        if target.hostname not in {"localhost", "127.0.0.1", "::1"}:
            pytest.fail("QDRANT_TEST_URL must be loopback")
        allowed = (target.hostname, target.port or 6333)

    def check(sock, address):
        if sock.family == socket.AF_UNIX:
            return
        if allowed and address[0] in {"127.0.0.1", "::1"}:
            if address[1] == allowed[1]:
                return
        raise AssertionError("Real network blocked in tests")

    def connect(sock, address):
        check(sock, address)
        return original(sock, address)

    def connect_ex(sock, address):
        check(sock, address)
        return original_ex(sock, address)

    def no_dns(*args, **kwargs):
        raise AssertionError("Real DNS blocked in tests")

    def resolve(host, port, *args, **kwargs):
        if allowed and host in {"localhost", "127.0.0.1", "::1"}:
            if int(port) == allowed[1]:
                return original_resolve(host, port, *args, **kwargs)
        return no_dns()

    def sendto(sock, data, *args):
        check(sock, args[-1])
        return original_sendto(sock, data, *args)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket.socket, "sendto", sendto)
    monkeypatch.setattr(socket, "getaddrinfo", resolve)
    monkeypatch.setattr(socket, "gethostbyname", no_dns)
    monkeypatch.setattr(socket, "gethostbyname_ex", no_dns)
    monkeypatch.setattr(socket, "gethostbyaddr", no_dns)


@pytest.fixture
def server_url():
    url = os.environ.get("QDRANT_TEST_URL")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("CI requires QDRANT_TEST_URL for real Qdrant integration")
        pytest.skip("Set QDRANT_TEST_URL to an isolated Qdrant v1.16.3")
    return url


class _Discard(Transport):
    def capture_envelope(self, envelope) -> None:  # noqa: ANN001
        pass


@pytest.fixture(autouse=True)
def _no_sentry_network(monkeypatch: pytest.MonkeyPatch):
    """OPS-01: no test may ever send to Sentry, even with a synthetic DSN set."""
    monkeypatch.setattr(monitoring, "_transport", _Discard())
    yield
    sentry_sdk.get_global_scope().set_client(None)
