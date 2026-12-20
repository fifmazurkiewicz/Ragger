"""RG-CLIENT-IDENTITY: every application has its own access — several keys, scopes,
lifetime, rotation and an audit trail. Expected behavior from the card
(isolated data, limits and change trail per application) and D-12."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ragger.auth.keys import ApiKeyService, AuthError
from ragger.db.store import _iso
from ragger.main import create_app

PEPPER = "test-pepper-0123456789abcdef0123456789abcdef"
SESSION = "integration-admin-session-token"


def _later(**delta: int) -> str:
    return _iso(datetime.now(UTC) + timedelta(**delta))


@pytest.fixture()
def svc(tmp_path: Path):
    service = ApiKeyService(tmp_path / "ci.sqlite", PEPPER)
    yield service
    service.close()


def test_apps_are_isolated_by_group_and_cannot_borrow_each_others_groups(svc):
    a, b = svc.create_group("bank-a"), svc.create_group("bank-b")
    key_a = svc.create_key(app_name="app-a", group_ids=[a], scopes=["read"])
    key_b = svc.create_key(app_name="app-b", group_ids=[b], scopes=["read"])
    assert svc.authenticate(key_a.key, "read").group_ids == {a}
    assert svc.authenticate(key_b.key, "read").group_ids == {b}
    # app-a already owns group a only: a new key cannot reach app-b's group
    with pytest.raises(ValueError):
        svc.create_key(app_name="app-a", group_ids=[b], scopes=["read"])
    # changing app-b's groups never alters app-a
    svc.set_key_groups(key_b.key_id, [a, b])
    assert svc.authenticate(key_a.key, "read").group_ids == {a}


def test_app_can_hold_several_keys_with_different_scopes(svc):
    g = svc.create_group("g")
    reader = svc.create_key(app_name="app", group_ids=[g], scopes=["read"])
    writer = svc.create_key(app_name="app", group_ids=[g], scopes=["read", "write"])
    svc.authenticate(reader.key, "read")
    with pytest.raises(AuthError) as denied:
        svc.authenticate(reader.key, "write")
    assert denied.value.code == "insufficient_scope"
    svc.authenticate(writer.key, "write")
    svc.revoke_key(reader.key_id)
    svc.authenticate(writer.key, "write")  # sibling key unaffected


def test_expired_key_is_rejected_like_an_unknown_one(svc):
    g = svc.create_group("g")
    issued = svc.create_key(
        app_name="app", group_ids=[g], scopes=["read"], expires_at=_later(hours=1)
    )
    svc.authenticate(issued.key, "read")
    svc._conn.execute(  # the lifetime elapses
        "UPDATE api_keys SET expires_at=? WHERE key_id=?",
        (_later(seconds=-5), issued.key_id),
    )
    with pytest.raises(AuthError) as err:
        svc.authenticate(issued.key, "read")
    assert err.value.code == "expired"
    assert svc.list_applications_admin() == []  # no active keys left


def test_cannot_issue_key_already_expired(svc):
    g = svc.create_group("g")
    with pytest.raises(ValueError):
        svc.create_key(
            app_name="app",
            group_ids=[g],
            scopes=["read"],
            expires_at=_later(seconds=-1),
        )


def test_rotation_keeps_lifetime_and_expired_key_cannot_be_rotated(svc):
    g = svc.create_group("g")
    exp = _later(days=1)
    old = svc.create_key(app_name="app", group_ids=[g], scopes=["read"], expires_at=exp)
    new = svc.rotate_key(old.key_id, grace_seconds=60)
    assert new is not None
    assert svc.get_key(new.key_id).expires_at == exp  # no silent lifetime extension
    svc._conn.execute(
        "UPDATE api_keys SET expires_at=? WHERE key_id=?",
        (_later(seconds=-5), new.key_id),
    )
    assert svc.rotate_key(new.key_id) is None


def test_audit_trail_records_lifecycle_without_secrets(svc):
    g1, g2 = svc.create_group("g1"), svc.create_group("g2")
    k = svc.create_key(app_name="app", group_ids=[g1], scopes=["read"], actor="admin")
    svc.create_key(app_name="other", group_ids=[g2], scopes=["read"])
    svc.set_key_groups(k.key_id, [g1, g2], actor="admin")
    new = svc.rotate_key(k.key_id, actor="admin")
    assert new is not None
    svc.revoke_key(new.key_id, actor="admin")
    events = [e["event"] for e in svc.list_audit("app")]
    assert events == [
        "key_revoked",
        "key_rotated",
        "key_groups_changed",
        "key_created",
    ]
    assert {e["app_name"] for e in svc.list_audit("app")} == {"app"}
    assert len(svc.list_audit()) == 5  # + other app's creation
    dump = str(svc.list_audit(limit=500))
    assert k.key not in dump and new.key not in dump and "key_hash" not in dump


def test_audit_survives_revoked_key_and_failed_revoke_is_not_logged(svc):
    g = svc.create_group("g")
    k = svc.create_key(app_name="app", group_ids=[g], scopes=["read"])
    assert svc.revoke_key(k.key_id)
    assert not svc.revoke_key(k.key_id)
    assert [e["event"] for e in svc.list_audit("app")] == ["key_revoked", "key_created"]


@pytest.fixture()
def admin(tmp_path: Path):
    service = ApiKeyService(tmp_path / "adm.sqlite", PEPPER)
    app = create_app()
    app.state.api_keys = service
    app.state.admin_session_secret = SESSION
    app.state.api_key_rotation_grace_seconds = 0
    client = TestClient(app)
    client.cookies.set("ragger_session", SESSION)
    yield client, service
    service.close()


def test_admin_creates_expiring_key_and_reads_audit(admin):
    client, svc = admin
    group = client.post("/v1/admin/groups", json={"name": "g"}).json()["group_id"]
    exp = _later(days=7)
    created = client.post(
        "/v1/admin/keys",
        json={"app_name": "app", "group_ids": [group], "expires_at": exp},
    )
    assert created.status_code == 201
    assert created.json()["expires_at"] == exp
    audit = client.get("/v1/admin/audit", params={"app_name": "app"}).json()["items"]
    assert [(e["event"], e["actor"]) for e in audit] == [("key_created", "admin")]
    assert created.json()["key"] not in str(audit)


def test_admin_rejects_past_or_naive_expiry_and_audit_needs_session(admin):
    client, svc = admin
    group = client.post("/v1/admin/groups", json={"name": "g"}).json()["group_id"]
    base = {"app_name": "app", "group_ids": [group]}
    past = client.post("/v1/admin/keys", json={**base, "expires_at": _later(days=-1)})
    naive = client.post(
        "/v1/admin/keys", json={**base, "expires_at": "2099-01-01T00:00:00"}
    )
    assert past.status_code == 422 and naive.status_code == 422
    client.cookies.clear()
    assert client.get("/v1/admin/audit").status_code == 401


def test_expired_key_gets_same_401_as_unknown_key_over_http(admin):
    client, svc = admin
    g = svc.create_group("g")
    issued = svc.create_key(app_name="app", group_ids=[g], scopes=["read"])
    svc._conn.execute(
        "UPDATE api_keys SET expires_at=? WHERE key_id=?",
        (_later(seconds=-5), issued.key_id),
    )
    client.cookies.clear()
    expired = client.post(
        "/v1/search",
        json={"query": "x"},
        headers={"Authorization": f"Bearer {issued.key}"},
    )
    unknown = client.post(
        "/v1/search",
        json={"query": "x"},
        headers={"Authorization": "Bearer rgr_" + "0" * 16 + ".nope"},
    )
    assert expired.status_code == unknown.status_code == 401

    def shape(response):  # trace_id is unique per request
        return {k: v for k, v in response.json().items() if k != "trace_id"}

    assert shape(expired) == shape(unknown)
