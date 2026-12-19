"""RG-rate-limits-quotas: jeden klient nie wyczerpie budżetu ani nie spowolni innych.

Oczekiwania z karty: limit zapytań i dzienny budżet kosztu na klucz, odpowiedź 429
z `Retry-After`, testy nadużyć. Limit minutowy to AUTH-06 (test_auth06_*)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from ragger.auth.keys import ApiKeyService, AuthError
from ragger.langfuse_trace import provider_fields
from ragger.search_api import router
from ragger.spend import SpendMiddleware

PEPPER = "test-pepper-0123456789abcdef0123456789abcdef"


@pytest.fixture()
def svc(tmp_path: Path):
    service = ApiKeyService(tmp_path / "q.sqlite", PEPPER, daily_cost_budget_usd=1.0)
    yield service
    service.close()


def _key(svc: ApiKeyService, name: str):
    group = svc.create_group(f"g-{name}")
    return svc.create_key(app_name=name, group_ids=[group], scopes=["read"])


def test_key_over_daily_budget_gets_429_with_retry_after_until_midnight(svc):
    key = _key(svc, "heavy")
    assert svc.authenticate(key.key, "read")
    svc.record_usage(key.key_id, 1.0)

    with pytest.raises(AuthError) as err:
        svc.authenticate(key.key, "read")

    assert err.value.code == "budget_exceeded"
    assert err.value.retry_after is not None and 1 <= err.value.retry_after <= 86401


def test_one_clients_spend_does_not_block_another(svc):
    heavy, light = _key(svc, "heavy"), _key(svc, "light")
    svc.record_usage(heavy.key_id, 5.0)

    assert svc.authenticate(light.key, "read")
    with pytest.raises(AuthError):
        svc.authenticate(heavy.key, "read")


def test_budget_resets_on_the_next_utc_day(svc, monkeypatch):
    key = _key(svc, "heavy")
    svc.record_usage(key.key_id, 2.0)
    monkeypatch.setattr("ragger.auth.keys._today", lambda: "2999-01-01")

    assert svc.authenticate(key.key, "read")


def test_zero_budget_means_no_cost_limit(tmp_path):
    service = ApiKeyService(tmp_path / "n.sqlite", PEPPER)
    try:
        key = _key(service, "free")
        service.record_usage(key.key_id, 1000.0)
        assert service.authenticate(key.key, "read")
    finally:
        service.close()


def test_unknown_key_cannot_burn_or_read_anyones_budget(svc):
    with pytest.raises(AuthError) as err:
        svc.authenticate("rgr_0000000000000000.nope", "read")

    assert (
        err.value.code == "invalid_key"
    )  # nie „budget_exceeded": brak wycieku o kluczach


def _probe_app(svc: ApiKeyService, cost: float) -> FastAPI:
    app = FastAPI()
    app.state.api_keys = svc
    app.add_middleware(SpendMiddleware)
    app.include_router(router)

    class Pipeline:
        async def retrieve(self, *_a: object, **_k: object):
            provider_fields({"usage": {"cost": cost}})  # jak odpowiedź OpenRouter
            from ragger.search import Retrieval

            return Retrieval([], [], [])

    app.state.search = Pipeline()
    return app


def test_search_spend_is_charged_to_the_calling_key_and_then_blocks_it(svc):
    key = _key(svc, "heavy")
    app = _probe_app(svc, cost=0.6)

    async def call() -> list[httpx.Response]:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://t"
        ) as api:
            headers = {"Authorization": f"Bearer {key.key}"}
            return [
                await api.post("/v1/search", json={"query": "opłata"}, headers=headers)
                for _ in range(3)
            ]

    first, second, third = asyncio.run(call())

    assert (first.status_code, second.status_code) == (200, 200)  # 0.6 → 1.2 ≥ 1.0
    assert third.status_code == 429
    assert third.json()["detail"]["error"] == "budget_exceeded"
    assert int(third.headers["Retry-After"]) >= 1
    assert svc.spent_today(key.key_id) == pytest.approx(1.2)
