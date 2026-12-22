"""RG-admin-log-stream: who may read logs, what an entry carries, filters and SSE."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_api_keys import PEPPER

from ragger.auth.keys import ApiKeyService
from ragger.main import create_app

ADMIN = "synthetic-admin-session-secret"


@pytest.fixture()
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("RAGGER_LOG_FILE", "true")
    monkeypatch.setenv("RAGGER_DEV_ADMIN_SESSION", ADMIN)
    monkeypatch.delenv("RAGGER_API_KEY_PEPPER", raising=False)
    service = ApiKeyService(tmp_path / "auth.sqlite", PEPPER)
    group = service.create_group("logs", slug="logs")
    service.create_application("bot-core", [group])
    keys = {
        scope: service.create_key(
            app_name="bot-core", group_ids=[group], scopes=[scope]
        )
        for scope in ("logs", "read")
    }
    with TestClient(create_app()) as client:
        client.app.state.api_keys = service
        yield client, {name: f"Bearer {key.key}" for name, key in keys.items()}, keys
    service.close()


def entries(client: TestClient, auth: str, **params: object) -> list[dict]:
    response = client.get(
        "/v1/admin/logs", params=params, headers={"Authorization": auth}
    )
    assert response.status_code == 200, response.text
    return response.json()["items"]


def test_logs_key_and_admin_session_may_read_others_may_not(api):
    client, auth, _ = api
    assert entries(client, auth["logs"]) is not None
    denied = client.get("/v1/admin/logs", headers={"Authorization": auth["read"]})
    assert denied.status_code == 403
    assert client.get("/v1/admin/logs").status_code == 401
    client.cookies.set("ragger_session", ADMIN)
    assert client.get("/v1/admin/logs").status_code == 200


def test_request_entry_carries_client_ids_and_application(api):
    client, auth, keys = api
    sent = client.get(
        "/v1/conversations",
        headers={
            "Authorization": auth["read"],
            "X-Request-Id": "req-42",
            "X-Conversation-Id": "conv-7",
        },
    )
    assert sent.headers["x-request-id"] == "req-42"
    (entry,) = entries(client, auth["logs"], request_id="req-42")
    assert entry["msg"] == "request"
    assert entry["conversation_id"] == "conv-7"
    assert entry["app_name"] == "bot-core"
    assert entry["route"] == "/v1/conversations"
    assert entry["status"] == sent.status_code
    assert entry["duration_ms"] >= 0
    assert keys["read"].key not in json.dumps(entry)
    assert entries(client, auth["logs"], conversation_id="conv-7") == [entry]


def test_an_id_that_is_not_identifier_shaped_is_replaced(api):
    client, auth, _ = api
    response = client.get(
        "/v1/conversations",
        headers={"Authorization": auth["read"], "X-Request-Id": 'a b" injected'},
    )
    assert response.headers["x-request-id"] != 'a b" injected'
    assert len(response.headers["x-request-id"]) == 32


def test_filters_by_level_text_time_and_limit_and_never_shows_keys(api):
    client, auth, keys = api
    log = logging.getLogger("ragger.test")
    log.info("older entry")
    log.warning("provider failed for %s", keys["read"].key)
    (warning,) = entries(client, auth["logs"], level="WARNING", q="PROVIDER")
    assert warning["msg"] == "provider failed for [REDACTED]"
    since = entries(client, auth["logs"], since=warning["ts"], level="WARNING")
    assert since == [warning]
    assert len(entries(client, auth["logs"], limit=1)) == 1
    naive = client.get(
        "/v1/admin/logs?since=2026-01-01T00:00:00",
        headers={"Authorization": auth["logs"]},
    )
    assert naive.status_code == 422


def test_stream_sends_entries_and_resumes_after_last_event_id(api):
    client, auth, _ = api
    client.app.state.log_stream_max_s = 0.0  # one pass over the buffer, then close
    logging.getLogger("ragger.test").warning("first")
    logging.getLogger("ragger.test").warning("second")
    first, _second = entries(client, auth["logs"], level="WARNING")
    response = client.get(
        "/v1/admin/logs/stream",
        params={"level": "WARNING"},
        headers={"Authorization": auth["logs"], "Last-Event-ID": str(first["seq"])},
    )
    assert response.headers["content-type"].startswith("text/event-stream")
    data = [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    assert [entry["msg"] for entry in data] == ["second"]


def test_console_polling_does_not_use_up_the_search_limit(api):
    client, _, _ = api
    service = client.app.state.api_keys
    group = service.create_group("limit", slug="limit")
    service.create_application("console", [group])
    key = service.create_key(
        app_name="console",
        group_ids=[group],
        scopes=["read", "logs"],
        rate_limit_per_minute=2,
    )
    auth = f"Bearer {key.key}"
    for _ in range(5):
        entries(client, auth)
    reads = [
        client.get("/v1/conversations", headers={"Authorization": auth}).status_code
        for _ in range(3)
    ]
    assert 429 not in reads[:2] and reads[2] == 429


def test_the_shape_the_simplybot_console_asks_for(api):
    """SimplyBot bot-core log_sources.py: these params, `items`, these field names."""
    client, auth, _ = api
    logging.getLogger("ragger.test").warning("shape")
    body = client.get(
        "/v1/admin/logs",
        params={"limit": 500, "level": "WARNING", "q": "shape"},
        headers={"Authorization": auth["logs"]},
    ).json()
    assert {"ts", "level", "logger", "msg", "seq"} <= set(body["items"][-1])


def test_the_question_is_logged_with_credentials_masked(api):
    client, auth, keys = api
    logging.getLogger("ragger.test").warning(
        "search",
        extra={"query": f"limit karty? Basic QWxhZGRpbjpvcGVu {keys['read'].key}"},
    )
    (entry,) = entries(client, auth["logs"], q="limit karty")
    assert entry["query"] == "limit karty? [REDACTED] [REDACTED]"


def test_entries_are_also_written_as_jsonl(api, tmp_path: Path):
    logging.getLogger("ragger.test").warning("to file")
    lines = (tmp_path / "logs" / "ragger.jsonl").read_text().splitlines()
    assert "to file" in [json.loads(line)["msg"] for line in lines]
