"""AUTH-03 API: /v1/admin/users (create, list, reset password), httpx ASGITransport."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from ragger.db.users import UserStore
from ragger.main import create_app

PASSWORD = "correct horse battery"
NEW_PASSWORD = "an entirely new passphrase"


@pytest.fixture()
def env(tmp_path: Path):
    store = UserStore(tmp_path / "users.sqlite")
    store.create_user("alice", PASSWORD, "user")
    store.create_user("root", PASSWORD, "admin")
    app = create_app()
    app.state.user_store = store
    app.state.admin_session_secret = ""
    yield app, store
    store.close()


def run(app: Any, fn: Callable[[httpx.AsyncClient], Awaitable[Any]]) -> Any:
    async def go() -> Any:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await fn(client)

    return asyncio.run(go())


def login(client: httpx.AsyncClient, who: str, password: str = PASSWORD):
    return client.post("/v1/auth/login", json={"login": who, "password": password})


def test_only_admin_session_may_manage_users(env) -> None:
    app, _ = env
    body = {"login": "bob", "password": PASSWORD}

    async def scenario(client: httpx.AsyncClient) -> None:
        assert (await client.get("/v1/admin/users")).status_code == 401
        await login(client, "alice")
        assert (await client.get("/v1/admin/users")).status_code == 403
        assert (await client.post("/v1/admin/users", json=body)).status_code == 403
        reset = await client.post(
            "/v1/admin/users/whatever/password", json={"new_password": NEW_PASSWORD}
        )
        assert reset.status_code == 403

    run(app, scenario)


def test_list_users_has_no_secrets(env) -> None:
    app, _ = env

    async def scenario(client: httpx.AsyncClient) -> None:
        await login(client, "root")
        response = await client.get("/v1/admin/users")
        assert response.status_code == 200
        items = response.json()["items"]
        assert [(u["login"], u["role"]) for u in items] == [
            ("alice", "user"),
            ("root", "admin"),
        ]
        assert all(set(u) == {"id", "login", "role"} for u in items)
        assert "hash" not in response.text and "password" not in response.text

    run(app, scenario)


def test_create_user_then_new_user_can_log_in(env) -> None:
    app, _ = env

    async def scenario(client: httpx.AsyncClient) -> None:
        await login(client, "root")
        created = await client.post(
            "/v1/admin/users",
            json={"login": " bob ", "password": NEW_PASSWORD, "role": "admin"},
        )
        assert created.status_code == 201
        assert created.json()["login"] == "bob" and created.json()["role"] == "admin"
        assert NEW_PASSWORD not in created.text
        default_role = await client.post(
            "/v1/admin/users", json={"login": "carol", "password": NEW_PASSWORD}
        )
        assert default_role.json()["role"] == "user"
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as other:
            assert (await login(other, "bob", NEW_PASSWORD)).status_code == 200

    run(app, scenario)


def test_create_user_validation_and_conflict(env) -> None:
    app, _ = env
    url = "/v1/admin/users"

    async def scenario(client: httpx.AsyncClient) -> None:
        await login(client, "root")
        taken = await client.post(url, json={"login": "ALICE", "password": PASSWORD})
        assert taken.status_code == 409
        assert taken.json()["error"] == "login_taken"
        short = await client.post(url, json={"login": "dave", "password": "short"})
        assert short.status_code == 422
        bad_login = await client.post(
            url, json={"login": "da ve!", "password": PASSWORD}
        )
        assert bad_login.status_code == 422
        bad_role = await client.post(
            url, json={"login": "dave", "password": PASSWORD, "role": "root"}
        )
        assert bad_role.status_code == 422
        extra = await client.post(
            url, json={"login": "dave", "password": PASSWORD, "id": "x"}
        )
        assert extra.status_code == 422

    run(app, scenario)


def test_reset_password_revokes_sessions_and_changes_credentials(env) -> None:
    app, store = env
    alice_id = next(u.id for u in store.list_users() if u.login == "alice")

    async def scenario(client: httpx.AsyncClient) -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as alice:
            assert (await login(alice, "alice")).status_code == 200
            await login(client, "root")
            short = await client.post(
                f"/v1/admin/users/{alice_id}/password", json={"new_password": "x"}
            )
            assert short.status_code == 422
            unknown = await client.post(
                "/v1/admin/users/nope/password", json={"new_password": NEW_PASSWORD}
            )
            assert unknown.status_code == 404
            ok = await client.post(
                f"/v1/admin/users/{alice_id}/password",
                json={"new_password": NEW_PASSWORD},
            )
            assert ok.status_code == 200 and ok.json() == {"status": "ok"}
            assert (await alice.get("/v1/auth/me")).status_code == 401
            assert (await client.get("/v1/auth/me")).status_code == 200
        assert (await login(client, "alice", PASSWORD)).status_code == 401
        assert (await login(client, "alice", NEW_PASSWORD)).status_code == 200

    run(app, scenario)


def test_users_api_unavailable_without_store() -> None:
    app = create_app()
    app.state.admin_session_secret = "dev-secret"

    async def scenario(client: httpx.AsyncClient) -> None:
        client.cookies.set("ragger_session", "dev-secret")
        assert (await client.get("/v1/admin/users")).status_code == 503

    run(app, scenario)
