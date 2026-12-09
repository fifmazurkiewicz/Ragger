"""AUTH-07 (slice): two callers with disjoint groups never reach each other's documents.

Covers `/v1/search` and `/v1/answer` for Bearer API keys. Retrieval is replaced by a
recorder, so the tests pin *what ACL reaches the pipeline* (the Qdrant filter is built
from it, see `acl_filter`) and that a foreign group is refused before any retrieval.
Real-Qdrant isolation of one application: `test_search_auth.py`.
"""

import pytest
from fastapi.testclient import TestClient
from qdrant_client import models as m
from test_api_keys import PEPPER

from ragger.auth.keys import ApiKeyService
from ragger.main import create_app
from ragger.qdrant import Principal, Scope, acl_filter
from ragger.search import Retrieval

ENDPOINTS = ["/v1/search", "/v1/answer"]


class Recorder:
    """Stands in for SearchPipeline; remembers the ACL each retrieval was given."""

    def __init__(self) -> None:
        self.calls: list[tuple[Principal, Scope | None]] = []

    async def retrieve(self, query, principal, scope=None, **kwargs):
        self.calls.append((principal, scope))
        return Retrieval([], [], [])


@pytest.fixture
def two_callers(tmp_path, monkeypatch):
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    service = ApiKeyService(tmp_path / "auth.sqlite", PEPPER)
    group_a = service.create_group("Bank A", slug="bank-a")
    group_b = service.create_group("Bank B", slug="bank-b")
    service.create_application("App A", [group_a])
    service.create_application("App B", [group_b])
    key_a = service.create_key(app_name="App A", group_ids=[group_a], scopes=["read"])
    key_b = service.create_key(app_name="App B", group_ids=[group_b], scopes=["read"])
    recorder = Recorder()
    with TestClient(create_app()) as client:
        client.app.state.api_keys = service
        client.app.state.search = recorder
        yield client, recorder, (key_a, group_a), (key_b, group_b)
    service.close()


def post(client, path, key, **body):
    return client.post(
        path,
        headers={"Authorization": f"Bearer {key.key}"},
        json={"query": "Ile kosztuje przelew?", **body},
    )


@pytest.mark.parametrize("path", ENDPOINTS)
def test_each_key_retrieves_only_with_its_own_group(two_callers, path):
    client, recorder, (key_a, group_a), (key_b, group_b) = two_callers

    assert post(client, path, key_a).status_code == 200
    assert post(client, path, key_b).status_code == 200

    assert recorder.calls, "retrieval was never reached"
    by_principal = {}
    for principal, scope in recorder.calls:
        assert principal.kind == "api_key"
        assert principal.owner_id is None  # no access to the local owner's documents
        assert scope is None
        by_principal.setdefault(principal.id, set()).add(principal.group_ids)
    assert by_principal == {
        key_a.key_id: {(group_a,)},
        key_b.key_id: {(group_b,)},
    }


@pytest.mark.parametrize("path", ENDPOINTS)
@pytest.mark.parametrize("a_asks_for_b", [True, False])
def test_foreign_group_is_forbidden_before_any_retrieval(
    two_callers, path, a_asks_for_b
):
    client, recorder, (key_a, group_a), (key_b, group_b) = two_callers
    key, mine, theirs = (
        (key_a, group_a, group_b) if a_asks_for_b else (key_b, group_b, group_a)
    )

    for groups in ([theirs], [mine, theirs]):
        response = post(client, path, key, scope={"group_ids": groups})
        assert response.status_code == 403
        assert response.json()["error"] == "forbidden_group"
        assert theirs not in response.text and key.key not in response.text

    assert recorder.calls == []


@pytest.mark.parametrize("path", ENDPOINTS)
def test_own_group_scope_only_narrows(two_callers, path):
    client, recorder, (key_a, group_a), _ = two_callers

    assert post(client, path, key_a, scope={"group_ids": [group_a]}).status_code == 200

    (principal, scope), *rest = recorder.calls
    assert not rest
    assert principal.group_ids == (group_a,)
    assert scope == Scope(group_ids=(group_a,))


@pytest.mark.parametrize("path", ENDPOINTS)
def test_caller_cannot_claim_another_identity_in_the_body(two_callers, path):
    client, recorder, (key_a, _), _ = two_callers

    for extra in ({"owner_id": "local"}, {"scope": {"owner_id": "local"}}):
        assert post(client, path, key_a, **extra).status_code == 422

    assert recorder.calls == []


def test_acl_filter_built_for_a_key_never_names_a_foreign_group():
    principal = Principal(owner_id=None, group_ids=("bank-a",), kind="api_key", id="k")

    plain = acl_filter(principal)
    allowed = plain.must[0]
    assert isinstance(allowed, m.Filter)
    (condition,) = allowed.should
    assert condition.key == "group_ids"
    assert condition.match == m.MatchAny(any=["bank-a"])

    # A scope is one more AND-ed requirement: it can narrow but never widen.
    narrowed = acl_filter(principal, Scope(group_ids=("bank-a",)))
    assert narrowed.must[0] == allowed
    assert len(narrowed.must) == len(plain.must) + 1


def test_principal_without_any_grant_gets_no_filter():
    with pytest.raises(PermissionError, match="principal_has_no_grants"):
        acl_filter(Principal(owner_id=None, group_ids=(), kind="api_key", id="k"))
