"""AUTH-02 API: /v1/auth/* with httpx ASGITransport (no network)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from ragger.auth.keys import ApiKeyService
from ragger.db.users import UserStore
from ragger.main import create_app

PEPPER = "test-pepper-0123456789abcdef0123456789abcdef"
PASSWORD = "correct horse battery"
NEW_PASSWORD = "an entirely new passphrase"


@pytest.fixture()
def env(tmp_path: Path):
    store = UserStore(tmp_path / "users.sqlite")
    store.create_user("alice", PASSWORD, "user")
    store.create_user("root", PASSWORD, "admin")
    app = create_app()
    app.state.user_store = store
    yield app, store
    store.close()


def run(app: Any, fn: Callable[[httpx.AsyncClient], Awaitable[Any]]) -> Any:
    async def go() -> Any:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await fn(client)

    return asyncio.run(go())


def login(client: httpx.AsyncClient, who: str = "alice", password: str = PASSWORD):
    return client.post("/v1/auth/login", json={"login": who, "password": password})


def test_login_sets_httponly_session_cookie_and_me_works(env) -> None:
    app, _ = env

    async def scenario(client: httpx.AsyncClient) -> None:
        response = await login(client, "ALICE")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok" and body["user"]["login"] == "alice"
        assert body["user"]["role"] == "user"
        assert "password" not in response.text and "hash" not in response.text
        cookie = response.headers["set-cookie"].lower()
        assert "ragger_session=" in cookie and "httponly" in cookie
        assert "samesite=lax" in cookie
        me = await client.get("/v1/auth/me")
        assert me.status_code == 200
        assert me.json() == {
            "id": body["user"]["id"],
            "login": "alice",
            "role": "user",
            "groups": [],
        }

    run(app, scenario)


def test_login_rejects_bad_credentials_uniformly(env) -> None:
    app, _ = env

    async def scenario(client: httpx.AsyncClient) -> None:
        wrong = await login(client, "alice", "nope")
        unknown = await login(client, "ghost", PASSWORD)
        assert wrong.status_code == unknown.status_code == 401
        assert wrong.json() == unknown.json()
        assert "set-cookie" not in wrong.headers

    run(app, scenario)


def test_login_unavailable_without_store() -> None:
    app = create_app()

    async def scenario(client: httpx.AsyncClient) -> None:
        assert (await login(client)).status_code == 503

    run(app, scenario)


def test_login_is_throttled_after_repeated_failures(env) -> None:
    app, _ = env

    async def scenario(client: httpx.AsyncClient) -> None:
        for _ in range(10):
            assert (await login(client, "alice", "nope")).status_code == 401
        blocked = await login(client, "alice", PASSWORD)
        assert blocked.status_code == 429
        assert blocked.headers["retry-after"]

    run(app, scenario)


def test_me_requires_session(env) -> None:
    app, _ = env

    async def scenario(client: httpx.AsyncClient) -> None:
        assert (await client.get("/v1/auth/me")).status_code == 401
        client.cookies.set("ragger_session", "forged")
        assert (await client.get("/v1/auth/me")).status_code == 401

    run(app, scenario)


def test_logout_invalidates_session(env) -> None:
    app, _ = env

    async def scenario(client: httpx.AsyncClient) -> None:
        await login(client)
        token = client.cookies.get("ragger_session")
        assert (await client.post("/v1/auth/logout")).status_code == 200
        client.cookies.set("ragger_session", token)  # replay the old cookie
        assert (await client.get("/v1/auth/me")).status_code == 401
        # idempotent without any session
        assert (await client.post("/v1/auth/logout")).status_code == 200

    run(app, scenario)


def test_change_password_flow(env) -> None:
    app, _ = env
    url = "/v1/auth/change-password"

    async def scenario(client: httpx.AsyncClient) -> None:
        assert (await login(client)).status_code == 200
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as second:
            assert (await login(second)).status_code == 200
            wrong = await client.post(
                url, json={"current_password": "nope", "new_password": NEW_PASSWORD}
            )
            assert wrong.status_code == 403
            short = await client.post(
                url, json={"current_password": PASSWORD, "new_password": "short"}
            )
            assert short.status_code == 422
            same = await client.post(
                url, json={"current_password": PASSWORD, "new_password": PASSWORD}
            )
            assert same.status_code == 422
            ok = await client.post(
                url,
                json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
            )
            assert ok.status_code == 200 and ok.json() == {"status": "ok"}
            assert (await client.get("/v1/auth/me")).status_code == 200
            assert (await second.get("/v1/auth/me")).status_code == 401
        assert (await login(client, "alice", PASSWORD)).status_code == 401
        assert (await login(client, "alice", NEW_PASSWORD)).status_code == 200

    run(app, scenario)


def test_change_password_requires_session(env) -> None:
    app, _ = env

    async def scenario(client: httpx.AsyncClient) -> None:
        response = await client.post(
            "/v1/auth/change-password",
            json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        )
        assert response.status_code == 401

    run(app, scenario)


def test_admin_user_session_opens_admin_panel_plain_user_does_not(
    env, tmp_path: Path
) -> None:
    app, _ = env
    service = ApiKeyService(tmp_path / "keys.sqlite", PEPPER)
    app.state.api_keys = service
    app.state.admin_session_secret = ""

    async def scenario(client: httpx.AsyncClient) -> None:
        assert (await client.get("/v1/admin/groups")).status_code == 401
        await login(client, "alice")
        assert (await client.get("/v1/admin/groups")).status_code == 403
        await login(client, "root")
        assert (await client.get("/v1/admin/groups")).status_code == 200

    try:
        run(app, scenario)
    finally:
        service.close()


def test_dev_admin_session_is_reported_as_full_access(env, tmp_path: Path) -> None:
    app, _ = env
    service = ApiKeyService(tmp_path / "keys.sqlite", PEPPER)
    app.state.api_keys = service
    app.state.admin_session_secret = "dev-secret"

    async def scenario(client: httpx.AsyncClient) -> None:
        client.cookies.set("ragger_session", "dev-secret")
        assert (await client.get("/v1/admin/groups")).status_code == 200
        response = await client.get("/v1/auth/me")
        assert response.status_code == 200
        assert response.json() == {
            "id": "admin",
            "login": "Administrator",
            "role": "admin",
            "groups": [],
            "access": "full",
        }
        assert "set-cookie" not in response.headers

    try:
        run(app, scenario)
    finally:
        service.close()
