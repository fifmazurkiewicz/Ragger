"""RG-mcp-server: MCP tools inherit the existing Bearer principal and ACL."""

import json

pytest_plugins = ["test_search_auth"]


def rpc(method: str, params: dict | None = None, request_id: int = 1) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": method,
        "params": params or {},
    }


def test_mcp_requires_read_bearer_and_lists_only_search_and_answer(authenticated):
    client, service, key, gid = authenticated
    writer = service.create_key(app_name="SimplyBot", group_ids=[gid], scopes=["write"])

    assert client.post("/mcp", json=rpc("tools/list")).status_code == 401
    denied = client.post(
        "/mcp",
        json=rpc("tools/list"),
        headers={"Authorization": f"Bearer {writer.key}"},
    )
    assert denied.status_code == 403

    response = client.post(
        "/mcp",
        json=rpc("tools/list"),
        headers={"Authorization": f"Bearer {key.key}"},
    )
    assert response.status_code == 200
    assert [tool["name"] for tool in response.json()["result"]["tools"]] == [
        "search",
        "answer",
    ]

    initialized = client.post(
        "/mcp",
        json=rpc("initialize", {"protocolVersion": "2025-03-26"}),
        headers={"Authorization": f"Bearer {key.key}"},
    ).json()["result"]
    assert initialized["protocolVersion"] == "2025-03-26"
    assert initialized["capabilities"] == {"tools": {"listChanged": False}}


def test_mcp_search_uses_existing_handler_and_preserves_group_isolation(
    authenticated, caplog
):
    client, _, key, _ = authenticated
    headers = {"Authorization": f"Bearer {key.key}"}

    good = client.post(
        "/mcp",
        json=rpc("tools/call", {"name": "search", "arguments": {"query": "q"}}),
        headers=headers,
    )
    assert good.status_code == 200
    assert good.json()["result"]["structuredContent"]["results"] == []

    denied = client.post(
        "/mcp",
        json=rpc(
            "tools/call",
            {
                "name": "search",
                "arguments": {
                    "query": "private query",
                    "scope": {"group_ids": ["foreign"]},
                },
            },
        ),
        headers=headers,
    )
    payload = denied.json()["result"]
    assert payload["isError"] is True
    assert payload["structuredContent"]["error"] == "forbidden_group"
    assert "private query" not in caplog.text
    assert key.key not in json.dumps(denied.json()) + caplog.text


def test_mcp_answer_returns_existing_answer_events(authenticated):
    client, _, key, _ = authenticated
    response = client.post(
        "/mcp",
        json=rpc("tools/call", {"name": "answer", "arguments": {"query": "q"}}),
        headers={"Authorization": f"Bearer {key.key}"},
    )
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["isError"] is False
    assert result["structuredContent"]["answer"]["text"] == "Nie wiem."
    assert result["structuredContent"]["answer"]["sources"] == []


def test_mcp_rejects_unknown_methods_tools_and_identity_fields(authenticated):
    client, _, key, _ = authenticated
    headers = {"Authorization": f"Bearer {key.key}"}
    unknown = client.post("/mcp", json=rpc("resources/list"), headers=headers)
    assert unknown.json()["error"]["code"] == -32601
    tool = client.post(
        "/mcp",
        json=rpc("tools/call", {"name": "delete", "arguments": {}}),
        headers=headers,
    )
    assert tool.json()["error"]["code"] == -32602
    identity = client.post(
        "/mcp",
        json=rpc(
            "tools/call",
            {"name": "search", "arguments": {"query": "q", "owner_id": "local"}},
        ),
        headers=headers,
    )
    assert identity.json()["result"]["isError"] is True
    assert "local" not in json.dumps(identity.json())
