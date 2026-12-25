"""RG-rate-limits-quotas: koszt dostawców LLM na żądanie, zapisywany na koncie klucza.

Koszt zgłasza `provider_fields` (tamtędy przechodzą odpowiedzi OpenRouter); akumulator
żyje w ContextVar ustawianym przez `SpendMiddleware` na czas żądania /v1/*.
"""

from __future__ import annotations

import logging
from contextvars import ContextVar
from typing import Any

from starlette.types import ASGIApp, Receive, Scope, Send

_LOG = logging.getLogger(__name__)
METERED_PATHS = ("/v1/search", "/v1/simplybot/search", "/v1/answer")


class Spend:
    def __init__(self) -> None:
        self.total = 0.0


_current: ContextVar[Spend | None] = ContextVar("ragger_spend", default=None)


def add_cost(cost: float) -> None:
    spend = _current.get()
    if spend is not None:
        spend.total += cost


class SpendMiddleware:
    """Po zakończeniu żądania dopisuje koszt do dziennego licznika klucza."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith(METERED_PATHS):
            await self.app(scope, receive, send)
            return
        spend = Spend()
        token = _current.set(spend)
        try:
            await self.app(scope, receive, send)
        finally:
            _current.reset(token)
            self._record(scope, spend)

    @staticmethod
    def _record(scope: Scope, spend: Spend) -> None:
        state: Any = scope.get("state") or {}
        key_id = state.get("spend_key_id")
        service = getattr(getattr(scope.get("app"), "state", None), "api_keys", None)
        if not key_id or service is None:
            return
        try:
            service.record_usage(key_id, spend.total)
        except Exception:  # noqa: BLE001 - licznik nie może psuć odpowiedzi
            _LOG.warning("usage_record_failed")
