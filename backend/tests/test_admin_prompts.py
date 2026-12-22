"""Admin prompt overrides: session gate, get/put/reset, loader fallback."""

from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from ragger.config import Settings
from ragger.db.migrations import CONTRACTS
from ragger.db.prompts import PromptOverrideStore
from ragger.main import create_app
from ragger.prompt_loader import PromptLoader, repo_prompts_dir

SESSION = "prompt-admin-session"


@pytest.fixture()
def prompts_env(tmp_path: Path):
    store = PromptOverrideStore(tmp_path / "prompts.sqlite")
    app = create_app()
    app.state.prompt_overrides = store
    app.state.prompt_loader = PromptLoader(Settings(), httpx.AsyncClient())
    app.state.admin_session_secret = SESSION
    client = TestClient(app)
    try:
        yield client, store
    finally:
        store.close()


def _session(client: TestClient) -> None:
    client.cookies.set("ragger_session", SESSION)


def test_prompts_require_session(prompts_env) -> None:
    client, _ = prompts_env
    assert client.get("/v1/admin/prompts").status_code == 401


def test_list_and_put_prompt(prompts_env) -> None:
    client, store = prompts_env
    _session(client)
    listed = client.get("/v1/admin/prompts")
    assert listed.status_code == 200
    items = listed.json()["items"]
    names = {i["name"] for i in items}
    assert names == {
        "answer",
        "query_rewrite",
        "query_normalize",
        "decompose",
    }
    assert all(i["overridden"] is False for i in items)
    put = client.put(
        "/v1/admin/prompts/answer",
        json={"body": "Nadpisany prompt testowy z cytatami [n]."},
    )
    assert put.status_code == 200
    body = put.json()
    assert body["overridden"] is True
    assert body["body"].startswith("Nadpisany")
    assert "Nie wiem." in body["default_body"]
    again = client.get("/v1/admin/prompts/answer").json()
    assert again["overridden"] is True
    assert store.get("answer") is not None


def test_reset_prompt(prompts_env) -> None:
    client, store = prompts_env
    _session(client)
    client.put("/v1/admin/prompts/decompose", json={"body": "override decompose"})
    assert store.get("decompose") is not None
    reset = client.delete("/v1/admin/prompts/decompose")
    assert reset.status_code == 204
    assert store.get("decompose") is None
    got = client.get("/v1/admin/prompts/decompose").json()
    assert got["overridden"] is False


def test_unknown_prompt_404(prompts_env) -> None:
    client, _ = prompts_env
    _session(client)
    assert client.get("/v1/admin/prompts/nope").status_code == 404
    assert client.put("/v1/admin/prompts/nope", json={"body": "x"}).status_code == 404


def test_loader_prefers_db_override(tmp_path: Path) -> None:
    store = PromptOverrideStore(tmp_path / "p.sqlite")
    store.put("answer", "OVERRIDE_ONLY_MARKER for loader")
    try:

        async def run() -> None:
            async with httpx.AsyncClient() as client:
                loader = PromptLoader(Settings(), client, override_get=store.get)
                text = await loader.get("answer")
                assert text == "OVERRIDE_ONLY_MARKER for loader"
                store.delete("answer")
                loader.invalidate("answer")
                fallback = await loader.get("answer")
                repo = (
                    repo_prompts_dir()
                    .joinpath("answer.md")
                    .read_text(encoding="utf-8")
                    .strip()
                )
                assert fallback == repo

        asyncio.run(run())
    finally:
        store.close()


def test_migration_drops_only_the_removed_drex_override(tmp_path) -> None:
    path = tmp_path / "old.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript((CONTRACTS / "prompt_overrides.sql").read_text())
    conn.execute("PRAGMA user_version=17")
    conn.executemany(
        "INSERT INTO prompt_overrides VALUES (?, ?, ?)",
        [("answer", "moje", "t1"), ("drex_noul", "martwe", "t2")],
    )
    conn.commit()
    conn.close()

    store = PromptOverrideStore(path)

    assert store.list_overrides() == {"answer": "moje"}
    store.put("query_normalize", "nowe")
    assert store.get("query_normalize") == "nowe"
    store.close()
