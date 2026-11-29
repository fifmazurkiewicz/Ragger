"""Langfuse Cloud ingestion over HTTPS (stdlib only; no SDK dependency).

Events are queued and sent by one daemon thread in batches to
`POST {base}/api/public/ingestion` with Basic auth. The queue is bounded: when
Langfuse is slow or down, new events are dropped (counted), never blocking the
caller. Failures are logged by exception class only; keys never reach logs.
"""

from __future__ import annotations

import base64
import json
import logging
import queue
import threading
import urllib.request
from collections.abc import Callable
from typing import Any

log = logging.getLogger("ragger.observability")

Post = Callable[[str, dict[str, str], bytes, float], None]


def _urllib_post(
    url: str, headers: dict[str, str], body: bytes, timeout: float
) -> None:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        resp.read()


class LangfuseHttpSink:
    def __init__(
        self,
        public_key: str,
        secret_key: str,
        base_url: str,
        *,
        post: Post = _urllib_post,
        max_queue: int = 1000,
        batch_size: int = 50,
        timeout: float = 5.0,
    ) -> None:
        token = base64.b64encode(f"{public_key}:{secret_key}".encode()).decode()
        self._headers = {
            "Authorization": f"Basic {token}",
            "Content-Type": "application/json",
        }
        self._url = base_url.rstrip("/") + "/api/public/ingestion"
        self._post = post
        self._batch_size = batch_size
        self._timeout = timeout
        self._queue: queue.Queue[dict[str, Any] | threading.Event | None] = queue.Queue(
            maxsize=max_queue
        )
        self.dropped = 0
        self._thread = threading.Thread(
            target=self._run, name="langfuse-sink", daemon=True
        )
        self._thread.start()

    def emit(self, event: dict[str, Any]) -> None:
        try:
            self._queue.put_nowait(event)
        except queue.Full:
            self.dropped += 1

    def flush(self, timeout: float = 5.0) -> None:
        done = threading.Event()
        try:
            self._queue.put(done, timeout=timeout)
        except queue.Full:
            return
        done.wait(timeout)

    def close(self) -> None:
        self.flush()
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            return
        self._thread.join(timeout=2.0)

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                return
            batch: list[dict[str, Any]] = []
            markers: list[threading.Event] = []
            stop = False
            while True:
                if item is None:
                    stop = True
                elif isinstance(item, threading.Event):
                    markers.append(item)
                else:
                    batch.append(item)
                if stop or len(batch) >= self._batch_size:
                    break
                try:
                    item = self._queue.get_nowait()
                except queue.Empty:
                    break
            self._send(batch)
            for marker in markers:
                marker.set()
            if stop:
                return

    def _send(self, batch: list[dict[str, Any]]) -> None:
        if not batch:
            return
        try:
            body = json.dumps({"batch": batch}, default=str).encode()
            self._post(self._url, self._headers, body, self._timeout)
        except Exception as exc:  # network, HTTP error, serialization
            log.warning(
                "langfuse_send_failed events=%d error=%s",
                len(batch),
                type(exc).__name__,
            )
