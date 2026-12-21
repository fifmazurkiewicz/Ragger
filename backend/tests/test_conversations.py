"""API-09: persisted conversations — CRUD, isolation between callers, history reuse."""

import pytest
from test_search_api import frames
from test_search_auth import authenticated  # noqa: F401  (fixture)

from ragger.search import Retrieval


def auth(key) -> dict[str, str]:
    return {"Authorization": f"Bearer {key.key}"}


def second_key(service):
    gid = service.create_group("Other", slug="other")
    service.create_application("Other", [gid])
    return service.create_key(app_name="Other", group_ids=[gid], scopes=["read"])


def create(client, key) -> str:
    response = client.post("/v1/conversations", headers=auth(key))
    assert response.status_code == 201
    return response.json()["conversation_id"]


def ask(client, key, conversation_id, query="pierwsze pytanie"):
    return client.post(
        "/v1/answer",
        headers=auth(key),
        json={"query": query, "conversation_id": conversation_id},
    )


def test_conversation_lifecycle_list_read_delete(authenticated):  # noqa: F811
    client, _, key, _ = authenticated
    first, second = create(client, key), create(client, key)
    ask(client, key, first, "Ile kosztuje przelew?")
    listed = client.get("/v1/conversations", headers=auth(key)).json()["items"]
    assert [c["conversation_id"] for c in listed] == [first, second]  # newest first
    assert listed[0]["title"] == "Ile kosztuje przelew?" and listed[0]["turns"] == 1
    assert listed[1]["title"] == "Nowa rozmowa" and listed[1]["turns"] == 0
    detail = client.get(f"/v1/conversations/{first}", headers=auth(key)).json()
    assert [t["seq"] for t in detail["items"]] == [1]
    assert detail["items"][0]["question"] == "Ile kosztuje przelew?"
    assert detail["items"][0]["abstain"] is True
    assert (
        client.delete(f"/v1/conversations/{first}", headers=auth(key)).status_code
        == 204
    )
    assert (
        client.get(f"/v1/conversations/{first}", headers=auth(key)).status_code == 404
    )
    assert (
        client.delete(f"/v1/conversations/{first}", headers=auth(key)).status_code
        == 404
    )
    left = client.get("/v1/conversations", headers=auth(key)).json()["items"]
    assert [c["conversation_id"] for c in left] == [second]


def test_other_caller_cannot_read_delete_or_write_into_a_conversation(
    authenticated,  # noqa: F811
):
    client, service, key, _ = authenticated
    intruder = second_key(service)
    conversation_id = create(client, key)
    ask(client, key, conversation_id, "prywatne pytanie")
    assert client.get("/v1/conversations", headers=auth(intruder)).json()["items"] == []
    for method, path in (
        ("GET", f"/v1/conversations/{conversation_id}"),
        ("DELETE", f"/v1/conversations/{conversation_id}"),
    ):
        response = client.request(method, path, headers=auth(intruder))
        assert response.status_code == 404
        assert "prywatne" not in response.text
    answer = ask(client, intruder, conversation_id, "wrogie pytanie")
    assert answer.status_code == 404
    assert answer.json()["error"] == "conversation_not_found"
    detail = client.get(
        f"/v1/conversations/{conversation_id}", headers=auth(key)
    ).json()
    assert [t["question"] for t in detail["items"]] == ["prywatne pytanie"]


def test_conversation_endpoints_require_a_key(authenticated):  # noqa: F811
    client, _, key, _ = authenticated
    conversation_id = create(client, key)
    assert client.post("/v1/conversations").status_code == 401
    assert client.get("/v1/conversations").status_code == 401
    assert client.get(f"/v1/conversations/{conversation_id}").status_code == 401
    assert client.delete(f"/v1/conversations/{conversation_id}").status_code == 401


def test_stale_session_cookie_does_not_override_valid_bearer(
    authenticated,  # noqa: F811
):
    client, _, key, _ = authenticated
    response = client.get(
        "/v1/conversations",
        headers={**auth(key), "Cookie": "ragger_session=stale"},
    )

    assert response.status_code == 200
    assert response.json() == {"items": []}


def test_stale_session_cookie_is_cleared_on_unauthorized_response(
    authenticated,  # noqa: F811
):
    client, *_ = authenticated
    response = client.get(
        "/v1/conversations", headers={"Cookie": "ragger_session=stale"}
    )

    assert response.status_code == 401
    assert response.json()["error"] == "invalid_session"
    assert response.headers["x-ragger-session-invalid"] == "1"
    cookie = response.headers["set-cookie"].lower()
    assert "ragger_session=" in cookie
    assert "max-age=0" in cookie
    assert "httponly" in cookie


def test_dev_admin_session_can_list_conversations_without_cookie_cleanup(
    authenticated,  # noqa: F811
):
    client, *_ = authenticated
    client.app.state.admin_session_secret = "dev-admin-secret"

    response = client.get(
        "/v1/conversations",
        headers={"Cookie": "ragger_session=dev-admin-secret"},
    )

    assert response.status_code == 200
    assert response.json() == {"items": []}
    assert "set-cookie" not in response.headers


def test_next_question_gets_previous_turns_as_history(authenticated):  # noqa: F811
    client, _, key, _ = authenticated
    seen = []

    class Rewriter:
        async def standalone(self, query, history):
            seen.append((query, [(t.role, t.content) for t in history]))
            return None

    class Pipeline:
        async def retrieve(self, query, *args, **kwargs):
            return Retrieval([], [], [])

    client.app.state.search = Pipeline()
    client.app.state.query_rewriter = Rewriter()
    conversation_id = create(client, key)
    assert ask(client, key, conversation_id, "Ile kosztuje przelew?").status_code == 200
    assert seen == []  # first turn: no history, rewriter not consulted
    assert ask(client, key, conversation_id, "a w banku B?").status_code == 200
    assert seen == [
        (
            "a w banku B?",
            [("user", "Ile kosztuje przelew?"), ("assistant", "Nie wiem.")],
        )
    ]


def test_history_is_capped_at_five_messages(authenticated):  # noqa: F811
    client, _, key, _ = authenticated
    seen = []

    class Rewriter:
        async def standalone(self, query, history):
            seen.append([t.content for t in history])
            return None

    client.app.state.query_rewriter = Rewriter()
    conversation_id = create(client, key)
    for n in range(4):
        ask(client, key, conversation_id, f"pytanie {n}")
    assert seen[-1] == [
        "Nie wiem.",
        "pytanie 1",
        "Nie wiem.",
        "pytanie 2",
        "Nie wiem.",
    ]


@pytest.mark.parametrize(
    "extra",
    [
        {"conversation_id": "not-a-uuid"},
        {
            "conversation_id": "5b2d7a54-0000-4000-8000-000000000000",
            "history": [{"role": "user", "content": "x"}],
        },
    ],
)
def test_invalid_conversation_reference_is_rejected(authenticated, extra):  # noqa: F811
    client, _, key, _ = authenticated
    response = client.post(
        "/v1/answer", headers=auth(key), json={"query": "q", **extra}
    )
    assert response.status_code == 422


def test_unknown_conversation_is_404_and_never_searches(authenticated):  # noqa: F811
    client, _, key, _ = authenticated

    class Pipeline:
        async def retrieve(self, *args, **kwargs):
            raise AssertionError("must not search for an unknown conversation")

    client.app.state.search = Pipeline()
    response = ask(client, key, "5b2d7a54-0000-4000-8000-000000000000")
    assert response.status_code == 404


def test_answer_without_conversation_is_not_persisted(authenticated):  # noqa: F811
    client, _, key, _ = authenticated
    response = client.post("/v1/answer", headers=auth(key), json={"query": "q"})
    assert response.status_code == 200
    assert [n for n, _ in frames(response.text)] == ["fragments", "answer", "done"]
    assert client.get("/v1/conversations", headers=auth(key)).json()["items"] == []


def test_persistence_failure_does_not_break_the_answer(authenticated, caplog):  # noqa: F811
    client, _, key, _ = authenticated
    conversation_id = create(client, key)

    def boom(*args, **kwargs):
        raise RuntimeError("synthetic-db-secret")

    client.app.state.ragger.store.add_turn = boom
    response = ask(client, key, conversation_id, "tajne pytanie użytkownika")
    assert response.status_code == 200
    assert [n for n, _ in frames(response.text)] == ["fragments", "answer", "done"]
    assert "tajne pytanie" not in caplog.text
    assert "synthetic-db-secret" not in caplog.text
