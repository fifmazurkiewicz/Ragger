"""QA-01 / D-120: export user question as Langfuse trace input for /v1/search."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import uuid4

import httpx
from pydantic import SecretStr
from starlette.requests import Request

from ragger.config import Settings

_LOG = logging.getLogger(__name__)
_SEARCH_TRACE_NAME = "v1/search"


class LangfuseTracer:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        base_url: str,
        public_key: str,
        secret_key: SecretStr,
    ) -> None:
        self._client = client
        self._base = base_url.rstrip("/")
        self._auth = (public_key, secret_key.get_secret_value())

    @classmethod
    def from_settings(
        cls, settings: Settings, client: httpx.AsyncClient
    ) -> LangfuseTracer | None:
        public = settings.langfuse_public_key.get_secret_value().strip()
        secret = settings.langfuse_secret_key.get_secret_value().strip()
        if not public or not secret:
            return None
        return cls(
            client,
            base_url=str(settings.langfuse_base_url),
            public_key=public,
            secret_key=settings.langfuse_secret_key,
        )

    async def record_search_input(self, *, trace_id: str, query: str) -> None:
        event_id = uuid4().hex
        now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        payload = {
            "batch": [
                {
                    "type": "trace-create",
                    "id": event_id,
                    "timestamp": now,
                    "body": {
                        "id": trace_id,
                        "timestamp": now,
                        "name": _SEARCH_TRACE_NAME,
                        "input": query,
                    },
                }
            ]
        }
        response = await self._client.post(
            f"{self._base}/api/public/ingestion",
            json=payload,
            auth=self._auth,
            timeout=5.0,
        )
        if response.status_code >= 400:
            msg = f"langfuse_ingestion_status_{response.status_code}"
            raise RuntimeError(msg)


async def emit_search_trace_input(
    request: Request,
    *,
    trace_id: str,
    query: str,
) -> None:
    """Best-effort; must not affect search availability."""
    tracer = getattr(request.app.state, "langfuse", None)
    if tracer is None:
        return
    try:
        await tracer.record_search_input(trace_id=trace_id, query=query)
    except Exception:
        _LOG.warning("langfuse_unavailable")
