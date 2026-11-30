"""ADMIN_LOGIN / ADMIN_PASSWORD → /v1/admin/login."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from ragger.api.admin_login import router as admin_login_router


def _client(*, login: str = "admin", password: str = "admin") -> TestClient:
    application = FastAPI()
    application.include_router(admin_login_router)
    application.state.admin_login = login
    application.state.admin_password = password
    application.state.admin_session_secret = password or ""
    return TestClient(application)


def test_admin_login_sets_cookie() -> None:
    client = _client()
    payload = {"login": "admin", "password": "admin"}
    response = client.post("/v1/admin/login", json=payload)
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert client.cookies.get("ragger_session") == "admin"


def test_admin_login_rejects_bad_password() -> None:
    client = _client()
    payload = {"login": "admin", "password": "nope"}
    response = client.post("/v1/admin/login", json=payload)
    assert response.status_code == 401


def test_admin_login_requires_env() -> None:
    client = _client(login="", password="")
    payload = {"login": "admin", "password": "admin"}
    response = client.post("/v1/admin/login", json=payload)
    assert response.status_code == 503
