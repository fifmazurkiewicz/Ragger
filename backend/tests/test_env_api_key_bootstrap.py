"""Stable local API key from RAGGER_API_KEY — idempotent, no rotate on restart."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ragger.auth.bootstrap import LOCAL_APP, ensure_env_api_key
from ragger.auth.keys import ApiKeyService, hash_key
from ragger.main import create_app

PEPPER = "bootstrap-pepper-0123456789abcdef01234567"
SAMPLE_KEY = "rgr_aaaaaaaaaaaaaaaa.localStableSecretValueForTestsOnly1"


def test_ensure_env_api_key_idempotent(tmp_path: Path) -> None:
    db = tmp_path / "ragger.db"
    service = ApiKeyService(db, PEPPER)
    try:
        assert ensure_env_api_key(service, SAMPLE_KEY) == "created"
        assert ensure_env_api_key(service, SAMPLE_KEY) == "exists"
        assert ensure_env_api_key(service, SAMPLE_KEY) == "exists"
        active = [k for k in service.list_keys() if k.revoked_at is None]
        assert len(active) == 1
        assert active[0].app_name == LOCAL_APP
        assert active[0].key_id == "aaaaaaaaaaaaaaaa"
        assert set(active[0].scopes) == {"read", "write"}
        principal = service.authenticate(SAMPLE_KEY, "read")
        assert principal.id == "aaaaaaaaaaaaaaaa"
        assert LOCAL_APP in principal.group_ids or "local" in principal.group_ids
    finally:
        service.close()


def test_ensure_env_api_key_empty_skipped(tmp_path: Path) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        assert ensure_env_api_key(service, "") == "skipped"
        assert ensure_env_api_key(service, "   ") == "skipped"
        assert service.list_keys() == []
    finally:
        service.close()


def test_ensure_env_api_key_reactivates_revoked(tmp_path: Path) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        assert ensure_env_api_key(service, SAMPLE_KEY) == "created"
        assert service.revoke_key("aaaaaaaaaaaaaaaa")
        assert ensure_env_api_key(service, SAMPLE_KEY) == "reactivated"
        assert service.authenticate(SAMPLE_KEY, "write").id == "aaaaaaaaaaaaaaaa"
        active = [k for k in service.list_keys() if k.revoked_at is None]
        assert len(active) == 1
        assert hash_key(SAMPLE_KEY, PEPPER)
    finally:
        service.close()


def test_extra_groups_grant_search_group_idempotently(tmp_path: Path) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        for expected in ("created", "exists", "exists"):
            assert (
                ensure_env_api_key(service, SAMPLE_KEY, extra_groups=["simplybot", " "])
                == expected
            )
        principal = service.authenticate(SAMPLE_KEY, "read")
        assert principal.group_ids == {"local", "simplybot"}
        assert len([k for k in service.list_keys() if k.revoked_at is None]) == 1
    finally:
        service.close()


def test_extra_groups_added_to_existing_key_without_rotation(tmp_path: Path) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        assert ensure_env_api_key(service, SAMPLE_KEY) == "created"
        assert service.authenticate(SAMPLE_KEY, "read").group_ids == {"local"}
        assert (
            ensure_env_api_key(service, SAMPLE_KEY, extra_groups=["simplybot"])
            == "exists"
        )
        assert service.authenticate(SAMPLE_KEY, "read").group_ids == {
            "local",
            "simplybot",
        }
    finally:
        service.close()


def test_extra_groups_keep_key_in_foreign_app(tmp_path: Path) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        gid = service.create_group("simplybot", slug="simplybot")
        issued = service.create_key(
            app_name="simplybot", group_ids=[gid], scopes=["read"]
        )
        assert (
            ensure_env_api_key(service, issued.key, extra_groups=["simplybot", "docs"])
            == "exists"
        )
        info = service.get_key(issued.key.split(".")[0][4:])
        assert info is not None and info.app_name == "simplybot"
        assert set(info.group_ids) == {"simplybot", "docs"}
    finally:
        service.close()


def test_invalid_extra_group_slug_does_not_break_startup(tmp_path: Path) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        assert (
            ensure_env_api_key(service, SAMPLE_KEY, extra_groups=["Bad Slug!"])
            == "created"
        )
        assert service.authenticate(SAMPLE_KEY, "read").group_ids == {"local"}
    finally:
        service.close()


def test_default_scopes_stay_read_write_without_groups_access(tmp_path: Path) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        assert (
            ensure_env_api_key(service, SAMPLE_KEY, explicit_scopes=[""]) == "created"
        )
        assert set(service.get_key("aaaaaaaaaaaaaaaa").scopes) == {"read", "write"}  # type: ignore[union-attr]
    finally:
        service.close()


def test_scopes_set_on_existing_key_idempotently_and_narrowing_works(
    tmp_path: Path,
) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        assert ensure_env_api_key(service, SAMPLE_KEY) == "created"
        for _ in range(2):
            ensure_env_api_key(
                service, SAMPLE_KEY, explicit_scopes=["read", "write", "groups"]
            )
            info = service.get_key("aaaaaaaaaaaaaaaa")
            assert info is not None and set(info.scopes) == {"groups", "read", "write"}
        assert (
            service.ensure_key_scopes("aaaaaaaaaaaaaaaa", ["groups", "read", "write"])
            is False
        )
        ensure_env_api_key(service, SAMPLE_KEY, explicit_scopes=["read"])
        assert set(service.get_key("aaaaaaaaaaaaaaaa").scopes) == {"read"}  # type: ignore[union-attr]
        # Unset later: existing scopes untouched (no silent widening).
        ensure_env_api_key(service, SAMPLE_KEY)
        assert set(service.get_key("aaaaaaaaaaaaaaaa").scopes) == {"read"}  # type: ignore[union-attr]
        assert len([k for k in service.list_keys() if k.revoked_at is None]) == 1
    finally:
        service.close()


def test_unknown_scope_fails_startup_with_readable_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pydantic import ValidationError

    from ragger.config import Settings

    monkeypatch.setenv("RAGGER_API_KEY_SCOPES", "read,admin")
    with pytest.raises(ValidationError, match="unknown scope 'admin'"):
        Settings()


def test_groups_scope_from_env_opens_v1_groups(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAGGER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("RAGGER_API_KEY_PEPPER", PEPPER)
    monkeypatch.setenv("RAGGER_API_KEY", SAMPLE_KEY)
    headers = {"Authorization": f"Bearer {SAMPLE_KEY}"}
    for scopes, expected in (("", 403), ("read,write,groups", 200)):
        monkeypatch.setenv("RAGGER_API_KEY_SCOPES", scopes)
        with TestClient(create_app()) as client:
            assert client.get("/v1/groups", headers=headers).status_code == expected
